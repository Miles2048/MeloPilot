import json
import subprocess
import unittest

from tests.test_integration import NODE, ROOT

STUB = """
const fs = require('node:fs');
const vm = require('node:vm');
const args = JSON.parse(fs.readFileSync(0, 'utf8'));
const writes = [];
const api = {};
for (const method of ['post', 'patch', 'delete']) {
    api[method] = async (path, options) => {
        writes.push([method, path, options ? JSON.parse(options.body) : null]);
        return {data: [{id:'p.new'}]};
    };
}
const mk = {isAuthorized:true, storefrontId:'cn', api};
const submit = vm.runInNewContext(fs.readFileSync('music_mcp/submit.js', 'utf8'),
                                 {MusicKit:{getInstance:()=>mk}});
submit(args).catch(()=>null).finally(()=>console.log(JSON.stringify(writes)));
"""


class SubmitTests(unittest.TestCase):
    def calls(self, action, **opts):
        args = dict(action=action, playlist_id="p.demo", storefront="cn")
        args.update(opts)
        return json.loads(subprocess.check_output([NODE, "-e", STUB], cwd=ROOT,
                                                  input=json.dumps(args).encode(), timeout=10))

    def test_routes_only_one_submission(self):
        base = "/v1/me/library/playlists"
        for action, verb, suffix in [("create", "post", ""), ("append", "post", "/p.demo/tracks"),
                                     ("rename", "patch", "/p.demo")]:
            with self.subTest(action=action):
                self.assertEqual(self.calls(action, body={"demo": 1}), [[verb, base + suffix, {"demo": 1}]])

    def test_remove_cannot_use_unverified_delete_route(self):
        self.assertEqual(self.calls("remove", member="i.demo"), [])

    def test_reject_missing_member_region_and_invalid_action(self):
        self.assertEqual(self.calls("remove"), [])
        self.assertEqual(self.calls("create", storefront="us"), [])
        self.assertEqual(self.calls("delete_playlist"), [])
