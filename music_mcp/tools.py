"""MCP registration. The four intent tools only prepare local plans."""
from mcp.types import ToolAnnotations

def register(app, invoke):
    preview = ToolAnnotations(destructiveHint=False, openWorldHint=True)

    @app.tool(annotations=preview)
    def create_playlist(name: str, catalog_ids: list[str], source_storefront: str | None = None) -> str:
        """Preview creation in order. Use catalog IDs. For a requested change, follow with apply_playlist_change."""
        return invoke("create_playlist", name=name, catalog_ids=catalog_ids, source_storefront=source_storefront)

    @app.tool(annotations=preview)
    def add_songs_to_playlist(playlist_id: str, catalog_ids: list[str], source_storefront: str | None = None) -> str:
        """Preview append to a library playlist. Duplicate tracks stop the plan."""
        return invoke("add_songs_to_playlist", playlist_id=playlist_id, catalog_ids=catalog_ids,
                      source_storefront=source_storefront)

    @app.tool(annotations=preview)
    def rename_playlist(playlist_id: str, name: str) -> str:
        """Preview a rename, retaining the playlist ID and its contents."""
        return invoke("rename_playlist", playlist_id=playlist_id, name=name)

    @app.tool(annotations=preview)
    def remove_song_from_playlist(playlist_id: str, position: int, catalog_id: str) -> str:
        """Preview removing one unique track by 1-based position and catalog ID. Never delete a library song."""
        return invoke("remove_song_from_playlist", playlist_id=playlist_id, position=position, catalog_id=catalog_id)

    @app.tool(annotations=ToolAnnotations(destructiveHint=True, idempotentHint=True))
    def apply_playlist_change(plan_id: str, request_id: str,
                              retry_unverified_removal: bool = False) -> str:
        """Apply a user-requested change once. Never apply a preview-only request.
        For ready_to_apply, proceed without asking again. For awaiting_confirmation the server prompts locally.
        Reuse request_id on retries. A changed permission mode requires a new preview.
        If interrupted or outcome_unknown, check get_operation. Never submit a replacement plan automatically.
        Only on explicit user request after checking an unknown removal, pass retry_unverified_removal=True
        with the ORIGINAL request_id for one attempt under the same local policy. Never set it on ordinary retries."""
        return invoke("apply_playlist_change", plan_id=plan_id, request_id=request_id,
                      retry_unverified_removal=retry_unverified_removal)

    @app.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
    def get_operation(plan_id: str) -> str:
        """Read a plan or verify an uncertain result again. Never resubmits music changes."""
        return invoke("get_operation", plan_id=plan_id)

    @app.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def list_operations(limit: int = 10, before: int | None = None, pending_only: bool = False,
                        include_previews: bool = False) -> str:
        """List this profile's recent operations, newest first. Pass next_before for older results.
        Limit 1-50. Defaults to submitted or cancelled plans. No playlist content is returned."""
        return invoke("list_operations", limit=limit, before=before, pending_only=pending_only,
                      include_previews=include_previews)

    @app.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
    def recover_operations(limit: int = 3, before: int | None = None) -> str:
        """Reconcile up to 5 interrupted operations by readback only, updating local history.
        Never resubmit changes. Use next_before for older items, get_operation for details."""
        return invoke("recover_operations", limit=limit, before=before)
