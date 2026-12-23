// Execute the production page function against a local GET-only MusicKit double.
const fs = require('node:fs');
const vm = require('node:vm');
const { request, replies } = JSON.parse(fs.readFileSync(0, 'utf8'));
const paths = [];
const mk = {
    isAuthorized: true,
    storefrontId: 'cn',
    api: {
        get: async path => {
            paths.push(path);
            if (!replies.length) throw Error("UNEXPECTED_REQUEST");
            return replies.shift();
        }
    }
};
const run = vm.runInNewContext(
    fs.readFileSync(require.resolve('../music_mcp/musickit.js'), 'utf8'),
    { MusicKit: { getInstance: () => mk } }
);
run(request).then(
    result => console.log(JSON.stringify({ result, paths })),
    error => console.log(JSON.stringify({ error: error.message, paths }))
);
