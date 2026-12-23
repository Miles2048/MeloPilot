// Read portions of upstream server.py (db7d89f, MIT). No user-supplied JavaScript.
async ({ operation, params }) => {
    const mk = MusicKit.getInstance();
    if (!mk?.isAuthorized) throw Error("AUTH_REQUIRED");
    const sf = mk.storefrontId;
    if (!/^[a-z]{2}$/.test(sf)) throw Error("STOREFRONT_UNKNOWN");

    function bodyOf(res) {
        const body = res.json || (Array.isArray(res.data?.data) ? res.data : res);
        const status = Number(res.status || body.errors?.[0]?.status || res.errors?.[0]?.status);
        if (status === 401) throw Error("AUTH_REQUIRED");
        if (status === 403) throw Error("LIBRARY_FORBIDDEN");
        if (body.errors?.length || res.errors?.length) throw Error("READ_FAILED");
        return body;
    }

    function rows(res) {
        const body = bodyOf(res);
        const page = Array.isArray(res.data) ? res.data : body.data;
        if (!Array.isArray(page)) throw Error("INCOMPLETE_PAGE");
        return page;
    }

    // Shared by get_my_playlists and get_playlist_tracks. Keep upstream's offset
    // pagination and response shapes, but fail closed on inconsistent pages.
    async function pages(path) {
        const items = [];
        const cursors = new Set();
        let total;
        for (let offset = 0; offset < 100000; ) {
            const res = await get(path + '?limit=100&offset=' + offset);
            const page = rows(res);
            const body = bodyOf(res);
            if (body.next) {
                if (cursors.has(body.next)) break;
                cursors.add(body.next);
            }
            if (total != null && body.meta?.total != null && total !== body.meta.total) break;
            total ??= body.meta?.total;
            items.push(...page);
            if (page.length > 100 || (total != null && items.length > total)) break;
            if (!body.next && (page.length < 100 || items.length === total)) {
                if (total != null && total !== items.length) break;
                return items;
            }
            if (!page.length) break;
            offset += page.length;
        }
        throw Error("INCOMPLETE_PAGE");
    }

    function song(s) {
        return {
            id: s.id,
            name: s.attributes.name,
            artist: s.attributes.artistName,
            album: s.attributes.albumName,
            artwork: s.attributes.artwork?.url ?? null,
            genres: s.attributes.genreNames ?? [],
            release_date: s.attributes.releaseDate ?? null,
            url: s.attributes.url ?? null,
            isrc: s.attributes.isrc ?? null,
            duration_ms: s.attributes.durationInMillis ?? null,
        };
    }

    async function get(path) {
        try {
            const res = await mk.api.get(path);
            bodyOf(res);
            return res;
        } catch (e) {
            const status = Number(e?.status || e?.response?.status || e?.errors?.[0]?.status);
            if (status === 401 || !mk.isAuthorized) throw Error("AUTH_REQUIRED");
            if (status === 403) throw Error("LIBRARY_FORBIDDEN");
            throw e;
        }
    }

    if (operation === 'library_page') {
        const res = await get('/v1/me/library/songs?limit=100&offset=' + params.offset);
        const body = bodyOf(res);
        const items = rows(res).map(s => ({...song(s), catalog_id:s.attributes.playParams?.catalogId ?? null}));
        return {items, total:body.meta?.total ?? null, more:!!body.next};
    }
    if (operation === 'check_access') {
        // Validate one page but never return the user's playlists.
        rows(await get('/v1/me/library/playlists?limit=1'));
        return true;
    }
    if (operation === 'search_songs') {
        const { query, limit } = params;
        const term = encodeURIComponent(query).replace(/%20/g, '+');
        const res = await get('/v1/catalog/' + sf + '/search?term=' + term + '&types=songs&limit=' + limit);
        const body = res.data || res.json || res;
        if (!body.results) throw Error("READ_FAILED");
        return (body.results.songs?.data || []).map(song);
    }
    if (operation === 'list_playlists' || operation === 'get_my_playlists') {
        const playlists = await pages('/v1/me/library/playlists');
        if (operation === 'list_playlists') {
            return playlists.map(p => ({id:p.id, name:p.attributes.name,
                editable:p.attributes.canEdit ?? null, count:p.attributes.trackCount ?? null,
                modified:p.attributes.lastModifiedDate ?? null}));
        }
        return playlists.filter(p => p.attributes.name === params.name).map(p => ({
            id: p.id,
            name: p.attributes.name,
        }));
    }
    if (operation === 'playlist_meta') {
        const res = await get('/v1/me/library/playlists/' + encodeURIComponent(params.playlist_id));
        const data = rows(res);
        if (data.length !== 1) throw Error('INCOMPLETE_PAGE');
        const p = data[0];
        return {id: p.id, name: p.attributes.name, editable: p.attributes.canEdit,
                description:p.attributes.description?.standard ?? null,
                modified:p.attributes.lastModifiedDate ?? null};
    }
    if (operation === 'get_playlist_tracks') {
        const tracks = await pages('/v1/me/library/playlists/' + encodeURIComponent(params.playlist_id) + '/tracks');
        // Extracted from move_playlists_to_folder. Map by library ID, since
        // batches may return out of order, omit a track or collapse duplicates.
        const libIds = [...new Set(tracks.filter(t => t.type === 'library-songs').map(t => t.id))];
        const catalog = new Map();
        for (let i = 0; i < libIds.length; i += 25) {
            const batch = libIds.slice(i, i + 25);
            const catRes = await get(
                '/v1/me/library/songs?ids=' + batch.map(encodeURIComponent).join(',') + '&include=catalog'
            );
            for (const item of rows(catRes)) {
                const catSongs = item.relationships?.catalog?.data || [];
                if (catSongs.length === 1) catalog.set(item.id, catSongs[0]);
            }
        }
        return tracks.map((t, i) => {
            const ref = t.type === 'songs' ? t : catalog.get(t.id);
            return { index: i + 1, ...song(t), type: t.type, catalog_id: ref?.id ?? null,
                     genres: ref?.attributes?.genreNames ?? t.attributes.genreNames ?? [],
                     release_date: ref?.attributes?.releaseDate ?? t.attributes.releaseDate ?? null,
                     url: ref?.attributes?.url ?? null,
                     artwork: ref?.attributes?.artwork?.url ?? t.attributes.artwork?.url ?? null,
                     isrc: ref?.attributes?.isrc ?? t.attributes.isrc ?? null };
        });
    }
    if (operation === 'catalog') {
        const { region, ids, isrc } = params;
        if (!/^[a-z]{2}$/.test(region)) throw Error("STOREFRONT_UNKNOWN");
        const filter = ids ? 'ids=' + ids.map(encodeURIComponent).join(',') : 'filter[isrc]=' + encodeURIComponent(isrc);
        const res = await get('/v1/catalog/' + region + '/songs?' + filter);
        if (bodyOf(res).next) throw Error("INCOMPLETE_PAGE");
        return rows(res).map(song);
    }
    throw Error("UNSUPPORTED_OPERATION");
}
