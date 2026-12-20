import json
import unittest
from unittest.mock import Mock, call, patch

import requests

from yunx_downloader.core import MediaKind, ParseError, parse


URL = "https://x.com/test/status/2115039599554941098"
ENDPOINT = "https://api.fxtwitter.com/status/2115039599554941098"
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

    def test_transient_errors_retry_then_stop_on_success(self):
        for failure in (requests.Timeout(), response({}, 404), response({"code": 404}), response({}, 503),
                        response({}, 429), response(None), response({"code": 500})):
            with self.subTest(failure=failure), patch("yunx_downloader.core.time.sleep") as sleep, \
                    patch("requests.Session.get", side_effect=[failure, post({"all": [PHOTO]})]) as get:
                self.assertEqual(parse(URL).image_count, 1)
                self.assertEqual(get.call_count, 2)
                sleep.assert_called_once_with(2)

    def test_last_error_is_preserved(self):
        with patch("yunx_downloader.core.time.sleep") as sleep, \
                patch("requests.Session.get", side_effect=[response({}, 503), requests.Timeout(), response({}, 404)]) as get:
            with self.assertRaises(ParseError) as error:
                parse(URL)
        self.assertEqual(error.exception.category, "not_found")
        self.assertEqual(get.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(2), call(5)])

    def test_no_media_or_hls_only_is_terminal(self):
        hls = {"type": "video", "thumbnail_url": PHOTO["url"], "variants": [{"url": "https://video.twimg.com/p.m3u8"}]}
        for entries, category in (([], "no_media"), ([hls], "no_mp4")):
            with self.subTest(category=category), patch("yunx_downloader.core.time.sleep") as sleep, \
                    patch("requests.Session.get", return_value=post({"all": entries})) as get:
                with self.assertRaises(ParseError) as error:
                    parse(URL)
                self.assertEqual(error.exception.category, category)
                get.assert_called_once()
                sleep.assert_not_called()
