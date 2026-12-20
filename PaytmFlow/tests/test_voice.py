"""Voice dictation regressions. No network, live key or microphone required."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
scratch = tempfile.TemporaryDirectory()
os.environ['FLOW_DATA'] = scratch.name

from app import app, ORIGIN
import voice


def clip(frames=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1,2,16000,0,"NONE",""))
        wav.writeframes(b'\x01\x12' * frames)
    return buffer.getvalue()


class VoiceTests(unittest.TestCase):
    headers = {"Origin": ORIGIN, "X-Flow": "1", "X-Voice-Consent": "gemini"}

    def setUp(self):
        self.client = app.test_client()
        voice._calls.clear()
        key = patch.object(voice, 'get_key', return_value='server-only-test-value')
        self.key = key.start()
        self.addCleanup(key.stop)
        link = patch.object(voice.http.client, 'HTTPSConnection')
        self.http = link.start()
        self.addCleanup(link.stop)
        self.response = self.http.return_value.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps({'candidates':[{
            'finishReason':'STOP', 'content':{'parts':[{'text':'No new payer. USD 1,200.'}]}
        }]}).encode()

    def post(self, data=None, mode='english', headers=None, mime='audio/wav'):
        return self.client.post('/api/voice/transcribe?mode='+mode, data=data if data is not None else clip(),
            base_url=ORIGIN, content_type=mime, headers=headers if headers is not None else self.headers)

    def test_local_routes_and_headers(self):
        for path in ['/', '/classic']:
            res = self.client.get(path, base_url=ORIGIN)
            self.assertIn('microphone=(self)',res.headers['Permissions-Policy'])
            self.assertIn(b'/static/voice.js',res.data)
            res.close()
        res = self.client.get('/api/voice/status',base_url=ORIGIN)
        self.assertEqual(res.json,{'configured':True})
        self.assertIn('microphone=()',res.headers['Permissions-Policy'])
        self.assertEqual(res.headers['Cache-Control'],'no-store')
        self.http.assert_not_called()

    def test_no_permission_no_upload(self):
        for header in self.headers:
            headers = dict(self.headers)
            del headers[header]
            self.assertEqual(self.post(headers=headers).status_code,403)
        self.key.return_value = ''
        self.assertEqual(self.post().status_code,503)
        self.http.assert_not_called()

    def test_invalid_clip_no_charge(self):
        for raw in (b'fake', clip(200), clip()+b'extra', clip(45*16000+1)):
            self.assertIn(self.post(raw).status_code,(400,413))
        self.assertEqual(self.post(mode='guess').status_code,400)
        self.assertEqual(self.post(mime='text/plain').status_code,400)
        self.http.assert_not_called()

    def test_draft_only(self):
        for mode in ('english', 'original'):
            r = self.post(mode=mode)
            self.assertEqual(r.json,{'text':'No new payer. USD 1,200.'})
            self.assertNotIn(b'server-only-test-value',r.data)
            _, path, body, headers = self.http.return_value.request.call_args.args
            self.assertNotIn('server-only-test-value',path)
            self.assertEqual(headers['x-goog-api-key'],'server-only-test-value')
            self.assertEqual(b'Translate' in body,mode=='english')
            self.assertNotIn(b'server-only-test-value',body)
            self.assertIn(b'audio/wav',body)
        self.assertFalse(any(Path(scratch.name).iterdir()))

    def test_failure_is_safe(self):
        self.response.status = 429
        self.assertEqual(self.post().status_code,429)
        self.response.status = 200
        self.response.read.return_value = b'{"candidates":[]}'
        self.assertEqual(self.post().status_code,422)
        self.response.read.return_value = self.response.read.return_value.replace(b'[]', b'[{"finishReason":"MAX_TOKENS"}]')
        self.assertEqual(self.post().status_code,422)
        self.response.read.side_effect = OSError('server-only-test-value')
        r = self.post()
        self.assertEqual(r.status_code,503)
        self.assertNotIn(b'server-only-test-value',r.data)

    def test_throttle(self):
        for _ in range(10):
            self.assertEqual(self.post().status_code,200)
        self.assertEqual(self.post().status_code,429)
        self.assertEqual(self.http.call_count,10)


if __name__ == '__main__':
    unittest.main()
