import json
import unittest
from unittest.mock import Mock, patch

import requests

from yunx_downloader.core import MediaKind, ParseError, parse


URL = "https://x.com/test/status/2115039599554941098"
ENDPOINT = "https://api.fxtwitter.com/status/2115039599554941098"
VX = "https://api.vxtwitter.com/i/status/2115039599554941098"
PHOTO = {"type": "photo", "url": "https://pbs.twimg.com/media/a.jpg:large?name=small&format=jpg"}
GIF = {"type": "gif", "url": "https://video.twimg.com/gif.mp4?tag=1"}
VIDEO = {
    "type": "video", "url": "https://video.twimg.com/low.mp4", "width": 720, "height": 1280,
    "formats": [
        {"url": "https://video.twimg.com/vid/avc1/720x1280/low.mp4", "bitrate": 1000},
        {"url": "https://video.twimg.com/vid/avc1/1080x1920/high.mp4", "bitrate": 9000},
        {"url": "https://video.twimg.com/playlist.m3u8", "bitrate": 20000},
    ],
}


def response(payload, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(payload).encode()
    return result


def post(media):
    return response({"code": 200, "tweet": {
        "id": "2115039599554941098", "text": "完整长文 &amp; 图片",
        "author": {"name": "tester", "screen_name": "test"}, "media": media,
    }})


def vx_post():
    return response({"tweetID": "2115039599554941098", "text": "Vx &amp; text",
                     "user_name": "test author", "user_screen_name": "test",
                     "media_extended": [
                         {"type": "video", "url": "https://video.twimg.com/high.mp4?tag=1",
                          "size": {"width": 720, "height": 1280}},
                         {"type": "image", "url": PHOTO["url"]},
                     ]})


class XTest(unittest.TestCase):
    def test_public_only_preserves_media_order_and_ignores_cookie(self):
        session = Mock(spec=requests.Session)
        session.get.return_value = post({"all": [PHOTO, VIDEO, GIF, {"type": "mosaic_photo"}]})
        with patch("yunx_downloader.core.requests.Session", return_value=session):
            parsed = parse(URL, cookie="auth_token=private; ct0=private")
        session.post.assert_not_called()
        session.get.assert_called_once()
        self.assertEqual(session.get.call_args.args[0], ENDPOINT)
        headers = session.get.call_args.kwargs["headers"]
        self.assertNotIn("Cookie", headers)
        self.assertNotIn("Authorization", headers)
        self.assertTrue(all("Cookie" not in item.headers for item in parsed.medias))
        self.assertEqual(parsed.author, "tester")
        self.assertEqual(parsed.canonical_url, URL)
        self.assertEqual(parsed.text, "完整长文 & 图片")
        self.assertEqual([media.kind for media in parsed.medias], [MediaKind.IMAGE, MediaKind.VIDEO, MediaKind.VIDEO])
        self.assertEqual(parsed.medias[0].url, "https://pbs.twimg.com/media/a.jpg?name=orig&format=jpg")
        self.assertTrue(parsed.medias[1].url.endswith("high.mp4"))
        self.assertIn("1080P", parsed.medias[1].quality)
        self.assertIn("9 kbps", parsed.medias[1].quality)
        self.assertEqual(parsed.medias[2].url, GIF["url"])

    def test_twitter_url_and_separate_media_arrays(self):
        with patch("requests.Session.get", return_value=post({"photos": [PHOTO], "videos": [GIF]})) as get:
            result = parse(URL.replace("x.com", "twitter.com"))
        self.assertEqual(get.call_args.args[0], ENDPOINT)
        self.assertEqual((result.image_count, result.video_count), (1, 1))

    def test_switches_immediately_to_vx_and_preserves_order(self):
        for failure in (requests.Timeout(), response({}, 404), response({"code": 404}), response({}, 503),
                        response({}, 429), response(None), response({"code": 500}), post({"all": []})):
            with self.subTest(failure=failure), patch("yunx_downloader.core.time.sleep") as sleep, \
                    patch("requests.Session.get", side_effect=[failure, vx_post()]) as get:
                result = parse(URL + "?s=private", cookie="private")
                self.assertEqual([c.args[0] for c in get.call_args_list], [ENDPOINT, VX])
                self.assertNotIn("private", str(get.call_args_list))
                sleep.assert_not_called()
                self.assertEqual(result.author, "test author")
                self.assertEqual(result.text, "Vx & text")
                self.assertEqual(result.canonical_url, URL)
                video, photo = result.medias
                self.assertEqual(video.kind, MediaKind.VIDEO)
                self.assertEqual(video.quality, "720P")
                self.assertEqual(video.url, "https://video.twimg.com/high.mp4?tag=1")
                self.assertEqual(photo.kind, MediaKind.IMAGE)
                self.assertEqual(photo.url, "https://pbs.twimg.com/media/a.jpg?name=orig&format=jpg")

    def test_unusable_vx_waits_then_retries_fx(self):
        html = response({})
        html._content = b"<html>Unavailable</html>"
        wrong_post = response({"tweetID": "123", "media_extended": [GIF]})
        unsafe_url = response({"tweetID": URL.split("/")[-1], "media_extended": [
            {"type": "image", "url": "https://pbs.twimg.com.invalid/image.jpg"},
        ]})
        for failure in (html, wrong_post, unsafe_url, requests.Timeout(), response({}, 404)):
            with self.subTest(failure=failure), patch("yunx_downloader.core.time.sleep") as sleep, \
                    patch("requests.Session.get", side_effect=[response({}, 404), failure, post({"all": [PHOTO]})]) as get:
                self.assertEqual(parse(URL).image_count, 1)
                self.assertEqual([c.args[0] for c in get.call_args_list], [ENDPOINT, VX, ENDPOINT])
                sleep.assert_called_once_with(3)

    def test_last_error_is_preserved(self):
        hls = {"type": "video", "thumbnail_url": PHOTO["url"], "variants": [{"url": "https://video.twimg.com/p.m3u8"}]}
        for final, category in ((response({}, 404), "not_found"), (post({}), "no_media"), (post({"all": [hls]}), "no_mp4")):
            with self.subTest(category=category), patch("yunx_downloader.core.time.sleep") as sleep, \
                    patch("requests.Session.get", side_effect=[response({}, 503), requests.Timeout(), final]) as get:
                with self.assertRaises(ParseError) as error:
                    parse(URL)
                self.assertEqual(error.exception.category, category)
                self.assertEqual(get.call_count, 3)
                sleep.assert_called_once_with(3)
