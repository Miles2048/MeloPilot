// Adapted from davenadkarni/apple-music-mcp db7d89f (MIT).
// Only the immutable server-side plan reaches this function.
async ({action, playlist_id, storefront, body}) => {
    const mk = MusicKit.getInstance();
    if (!mk.isAuthorized || mk.storefrontId !== storefront) throw Error("STALE_PLAN");
    const base = '/v1/me/library/playlists';
    const url = base + '/' + encodeURIComponent(playlist_id);
    const options = {body: JSON.stringify(body)};
    if (action === "create") {
        const playlist = await mk.api.post(base, options);
        const arr = Array.isArray(playlist.data) ? playlist.data :
                    (playlist.json?.data || playlist.data?.data || []);
        return arr[0]?.id || null;
    }
    if (!playlist_id) throw Error("INVALID_TARGET");
    if (action === "append") {
        await mk.api.post(url + '/tracks', options);
    } else if (action === "rename") {
        await mk.api.patch(url, options);
    } else {
        throw Error("UNSUPPORTED_OPERATION");
    }
    return playlist_id;
}
