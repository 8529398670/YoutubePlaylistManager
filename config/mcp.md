# YouTube Playlist Manager MCP tools

This file is generated: do not edit it. Change the tools next to their handlers and run `scripts/api_docs.sh`. Every route is in [api.md](api.md).

Every tool POST /mcp offers. Written by scripts/api_docs.sh from the registered tools; do not edit by hand. A key sees the tools its role allows (adminOnly ones need an admin key), and a tool whose feature is switched off answers like one that does not exist. route is the HTTP route the tool stands for, with the same rules; http_only are the routes a key may call that have no tool, and why.

|  |  |
|---|---|
| Endpoint | `POST /mcp` |
| Transport | Streamable HTTP, stateless: one JSON-RPC message per POST, a JSON reply |
| Auth | Authorization: Bearer <API key> |

| Tool | Route | Who | What |
|---|---|---|---|
| [`add_to_own_playlist`](#add_to_own_playlist) | [`POST /api/lists/{name}/items/add`](api.md#post-apilistsnameitemsadd) | any key | Add videos to a playlist of your own |
| [`add_to_playlist`](#add_to_playlist) | [`POST /api/playlists/{playlist_id}/videos/add`](api.md#post-apiplaylistsplaylist_idvideosadd) | any key | Add videos to a playlist |
| [`admin_cancel_login_link`](#admin_cancel_login_link) | [`POST /api/admin/users/{user_id}/cancel-login-link`](api.md#post-apiadminusersuser_idcancel-login-link) | admin keys | Stop an account's login link working (admin) |
| [`admin_cancel_login_link_bulk`](#admin_cancel_login_link_bulk) | [`POST /api/bulk/admin/users/cancel-login-link`](api.md#post-apibulkadminuserscancel-login-link) | admin keys | Stop an account's login link working, for many at once (admin) |
| [`admin_copy_user_data`](#admin_copy_user_data) | [`POST /api/admin/users/{user_id}/copy-from`](api.md#post-apiadminusersuser_idcopy-from) | admin keys | Copy another account's data into this one (admin) |
| [`admin_create_invite_link`](#admin_create_invite_link) | [`POST /api/admin/invite-links`](api.md#post-apiadmininvite-links) | admin keys | Create an invite link (admin) |
| [`admin_create_mirror`](#admin_create_mirror) | [`POST /api/admin/mirrors`](api.md#post-apiadminmirrors) | admin keys | Mirror one account's data into another (admin) |
| [`admin_create_user`](#admin_create_user) | [`POST /api/admin/users`](api.md#post-apiadminusers) | admin keys | Create an account (admin) |
| [`admin_create_view_link`](#admin_create_view_link) | [`POST /api/admin/users/{user_id}/view-links`](api.md#post-apiadminusersuser_idview-links) | admin keys | Make a view link to an account (admin) |
| [`admin_delete_invite_link`](#admin_delete_invite_link) | [`POST /api/admin/invite-links/{link_id}/delete`](api.md#post-apiadmininvite-linkslink_iddelete) | admin keys | Delete an invite link (admin) |
| [`admin_delete_invite_link_bulk`](#admin_delete_invite_link_bulk) | [`POST /api/bulk/admin/invite-links/delete`](api.md#post-apibulkadmininvite-linksdelete) | admin keys | Delete an invite link, for many at once (admin) |
| [`admin_delete_mirror`](#admin_delete_mirror) | [`POST /api/admin/mirrors/{mirror_id}/delete`](api.md#post-apiadminmirrorsmirror_iddelete) | admin keys | End a mirror (admin) |
| [`admin_delete_user`](#admin_delete_user) | [`POST /api/admin/users/{user_id}/delete`](api.md#post-apiadminusersuser_iddelete) | admin keys | Delete an account (admin) |
| [`admin_delete_user_bulk`](#admin_delete_user_bulk) | [`POST /api/bulk/admin/users/delete`](api.md#post-apibulkadminusersdelete) | admin keys | Delete an account, for many at once (admin) |
| [`admin_get_theme_defaults`](#admin_get_theme_defaults) | [`GET /api/admin/theme-defaults`](api.md#get-apiadmintheme-defaults) | admin keys | Default themes (admin) |
| [`admin_list_files`](#admin_list_files) | [`GET /api/admin/files`](api.md#get-apiadminfiles) | admin keys | List everyone's files (admin) |
| [`admin_list_invite_links`](#admin_list_invite_links) | [`GET /api/admin/invite-links`](api.md#get-apiadmininvite-links) | admin keys | List invite links (admin) |
| [`admin_list_mirrors`](#admin_list_mirrors) | [`GET /api/admin/mirrors`](api.md#get-apiadminmirrors) | admin keys | Mirrors between accounts (admin) |
| [`admin_list_user_sessions`](#admin_list_user_sessions) | [`GET /api/admin/users/{user_id}/sessions`](api.md#get-apiadminusersuser_idsessions) | admin keys | An account's signed-in devices (admin) |
| [`admin_list_users`](#admin_list_users) | [`GET /api/admin/users`](api.md#get-apiadminusers) | admin keys | List users (admin) |
| [`admin_list_view_links`](#admin_list_view_links) | [`GET /api/admin/users/{user_id}/view-links`](api.md#get-apiadminusersuser_idview-links) | admin keys | An account's view links (admin) |
| [`admin_reissue_login`](#admin_reissue_login) | [`POST /api/admin/users/{user_id}/reissue-login`](api.md#post-apiadminusersuser_idreissue-login) | admin keys | A new login link for an account (admin) |
| [`admin_rename_invite_link`](#admin_rename_invite_link) | [`POST /api/admin/invite-links/{link_id}/rename`](api.md#post-apiadmininvite-linkslink_idrename) | admin keys | Rename an invite link (admin) |
| [`admin_rename_user`](#admin_rename_user) | [`POST /api/admin/users/{user_id}/rename`](api.md#post-apiadminusersuser_idrename) | admin keys | Rename someone (admin) |
| [`admin_reset_two_factor`](#admin_reset_two_factor) | [`POST /api/admin/users/{user_id}/reset-two-factor`](api.md#post-apiadminusersuser_idreset-two-factor) | admin keys | Turn off an account's two-factor (admin) |
| [`admin_reset_two_factor_bulk`](#admin_reset_two_factor_bulk) | [`POST /api/bulk/admin/users/reset-two-factor`](api.md#post-apibulkadminusersreset-two-factor) | admin keys | Turn off an account's two-factor, for many at once (admin) |
| [`admin_restore_invite_link`](#admin_restore_invite_link) | [`POST /api/admin/invite-links/{link_id}/restore`](api.md#post-apiadmininvite-linkslink_idrestore) | admin keys | Undo deleting an invite link (admin) |
| [`admin_restore_invite_link_bulk`](#admin_restore_invite_link_bulk) | [`POST /api/bulk/admin/invite-links/restore`](api.md#post-apibulkadmininvite-linksrestore) | admin keys | Undo deleting an invite link, for many at once (admin) |
| [`admin_revoke_access`](#admin_revoke_access) | [`POST /api/admin/users/{user_id}/revoke-access`](api.md#post-apiadminusersuser_idrevoke-access) | admin keys | Revoke a user's access (admin) |
| [`admin_revoke_access_bulk`](#admin_revoke_access_bulk) | [`POST /api/bulk/admin/users/revoke-access`](api.md#post-apibulkadminusersrevoke-access) | admin keys | Revoke a user's access, for many at once (admin) |
| [`admin_revoke_invite_link`](#admin_revoke_invite_link) | [`POST /api/admin/invite-links/{link_id}/revoke`](api.md#post-apiadmininvite-linkslink_idrevoke) | admin keys | Switch off an invite link (admin) |
| [`admin_revoke_invite_link_bulk`](#admin_revoke_invite_link_bulk) | [`POST /api/bulk/admin/invite-links/revoke`](api.md#post-apibulkadmininvite-linksrevoke) | admin keys | Switch off an invite link, for many at once (admin) |
| [`admin_revoke_user_session`](#admin_revoke_user_session) | [`POST /api/admin/users/{user_id}/sessions/{session_id}/revoke`](api.md#post-apiadminusersuser_idsessionssession_idrevoke) | admin keys | Sign out one of an account's devices (admin) |
| [`admin_revoke_user_session_bulk`](#admin_revoke_user_session_bulk) | [`POST /api/bulk/admin/users/sessions/revoke`](api.md#post-apibulkadminuserssessionsrevoke) | admin keys | Sign out one of an account's devices, for many at once (admin) |
| [`admin_revoke_view_link`](#admin_revoke_view_link) | [`POST /api/admin/users/{user_id}/view-links/{link_id}/revoke`](api.md#post-apiadminusersuser_idview-linkslink_idrevoke) | admin keys | Stop an account's view link (admin) |
| [`admin_set_invite_link_limits`](#admin_set_invite_link_limits) | [`POST /api/admin/invite-links/{link_id}/limits`](api.md#post-apiadmininvite-linkslink_idlimits) | admin keys | Change an invite link's places and expiry (admin) |
| [`admin_set_theme_defaults`](#admin_set_theme_defaults) | [`POST /api/admin/theme-defaults`](api.md#post-apiadmintheme-defaults) | admin keys | Replace the default themes (admin) |
| [`admin_set_user_disabled`](#admin_set_user_disabled) | [`POST /api/admin/users/{user_id}/disabled`](api.md#post-apiadminusersuser_iddisabled) | admin keys | Disable or enable a user (admin) |
| [`admin_set_user_disabled_bulk`](#admin_set_user_disabled_bulk) | [`POST /api/bulk/admin/users/disabled`](api.md#post-apibulkadminusersdisabled) | admin keys | Disable or enable a user, for many at once (admin) |
| [`admin_set_user_expiry`](#admin_set_user_expiry) | [`POST /api/admin/users/{user_id}/expiry`](api.md#post-apiadminusersuser_idexpiry) | admin keys | Set when an account expires (admin) |
| [`admin_set_user_role`](#admin_set_user_role) | [`POST /api/admin/users/{user_id}/role`](api.md#post-apiadminusersuser_idrole) | admin keys | Change an account's role (admin) |
| [`admin_set_user_role_bulk`](#admin_set_user_role_bulk) | [`POST /api/bulk/admin/users/role`](api.md#post-apibulkadminusersrole) | admin keys | Change an account's role, for many at once (admin) |
| [`admin_set_user_theme`](#admin_set_user_theme) | [`POST /api/admin/users/{user_id}/theme`](api.md#post-apiadminusersuser_idtheme) | admin keys | Give an account a theme (admin) |
| [`admin_storage`](#admin_storage) | [`GET /api/admin/storage`](api.md#get-apiadminstorage) | admin keys | Storage for everyone (admin) |
| [`admin_switch_on_invite_link`](#admin_switch_on_invite_link) | [`POST /api/admin/invite-links/{link_id}/switch-on`](api.md#post-apiadmininvite-linkslink_idswitch-on) | admin keys | Switch an invite link back on (admin) |
| [`admin_switch_on_invite_link_bulk`](#admin_switch_on_invite_link_bulk) | [`POST /api/bulk/admin/invite-links/switch-on`](api.md#post-apibulkadmininvite-linksswitch-on) | admin keys | Switch an invite link back on, for many at once (admin) |
| [`admin_sync_mirror`](#admin_sync_mirror) | [`POST /api/admin/mirrors/{mirror_id}/sync`](api.md#post-apiadminmirrorsmirror_idsync) | admin keys | Bring a mirror up to date now (admin) |
| [`answer_suggestion`](#answer_suggestion) | [`POST /api/suggestions/answer`](api.md#post-apisuggestionsanswer) | any key | Answer a suggestion |
| [`cancel_my_login_link`](#cancel_my_login_link) | [`POST /api/account/login-link/cancel`](api.md#post-apiaccountlogin-linkcancel) | any key | Stop your own login link working |
| [`clear_watch_time`](#clear_watch_time) | [`POST /api/watched/clear`](api.md#post-apiwatchedclear) | any key | Delete the watch history and progress |
| [`create_my_login_link`](#create_my_login_link) | [`POST /api/account/login-link`](api.md#post-apiaccountlogin-link) | any key | A login link for yourself |
| [`create_own_playlist`](#create_own_playlist) | [`POST /api/lists`](api.md#post-apilists) | any key | Create a playlist of your own |
| [`create_playlist`](#create_playlist) | [`POST /api/playlists`](api.md#post-apiplaylists) | any key | Create a playlist |
| [`create_schedule`](#create_schedule) | [`POST /api/schedules`](api.md#post-apischedules) | any key | Create a schedule |
| [`delete_own_playlist`](#delete_own_playlist) | [`POST /api/lists/{name}/delete`](api.md#post-apilistsnamedelete) | any key | Delete a playlist of your own |
| [`delete_schedule`](#delete_schedule) | [`POST /api/schedules/{name}/delete`](api.md#post-apischedulesnamedelete) | any key | Delete a schedule |
| [`edit_own_playlist`](#edit_own_playlist) | [`POST /api/lists/{name}/edit`](api.md#post-apilistsnameedit) | any key | Change a playlist of your own |
| [`edit_playlist`](#edit_playlist) | [`POST /api/playlists/{playlist_id}/edit`](api.md#post-apiplaylistsplaylist_idedit) | any key | Edit a playlist's details |
| [`edit_schedule`](#edit_schedule) | [`POST /api/schedules/{name}/edit`](api.md#post-apischedulesnameedit) | any key | Change a schedule |
| [`explain_skip`](#explain_skip) | [`POST /api/skipped/{video_id}/why`](api.md#post-apiskippedvideo_idwhy) | any key | Say why you skipped a video |
| [`files_delete`](#files_delete) | [`POST /api/files/{file_id}/delete`](api.md#post-apifilesfile_iddelete) | any key | Delete a file |
| [`files_delete_bulk`](#files_delete_bulk) | [`POST /api/bulk/files/delete`](api.md#post-apibulkfilesdelete) | any key | Delete a file, for many at once |
| [`files_download_url`](#files_download_url) | [`GET /api/files/{file_id}/download`](api.md#get-apifilesfile_iddownload) | any key | Where to download a file |
| [`files_finish_upload`](#files_finish_upload) | [`POST /api/files/{file_id}/finish`](api.md#post-apifilesfile_idfinish) | any key | Finish an upload |
| [`files_get`](#files_get) | [`GET /api/files/{file_id}`](api.md#get-apifilesfile_id) | any key | One of your files |
| [`files_list`](#files_list) | [`GET /api/files`](api.md#get-apifiles) | any key | List your files |
| [`files_rename`](#files_rename) | [`POST /api/files/{file_id}/rename`](api.md#post-apifilesfile_idrename) | any key | Rename a file |
| [`files_restore`](#files_restore) | [`POST /api/files/{file_id}/restore`](api.md#post-apifilesfile_idrestore) | any key | Restore a deleted file |
| [`files_restore_bulk`](#files_restore_bulk) | [`POST /api/bulk/files/restore`](api.md#post-apibulkfilesrestore) | any key | Restore a deleted file, for many at once |
| [`files_start_upload`](#files_start_upload) | [`POST /api/files`](api.md#post-apifiles) | any key | Start uploading a file |
| [`find_title`](#find_title) | [`POST /api/titles/{video_id}/find`](api.md#post-apititlesvideo_idfind) | any key | Look a video's title up again |
| [`forget_answer`](#forget_answer) | [`POST /api/suggestions/forget`](api.md#post-apisuggestionsforget) | any key | Take back a no |
| [`get_censor_settings`](#get_censor_settings) | [`GET /api/censor/settings`](api.md#get-apicensorsettings) | any key | Show your bad words |
| [`get_channel_censor`](#get_channel_censor) | [`GET /api/censor/channels/{channel_id}`](api.md#get-apicensorchannelschannel_id) | any key | Show the censoring of a channel |
| [`get_edit`](#get_edit) | [`GET /api/edits/{edit_id}`](api.md#get-apieditsedit_id) | any key | Show an edit |
| [`get_history_video`](#get_history_video) | [`GET /api/history/videos/{video_id}`](api.md#get-apihistoryvideosvideo_id) | any key | Show a watched video's history |
| [`get_managed`](#get_managed) | [`GET /api/playlists/{playlist_id}/managed`](api.md#get-apiplaylistsplaylist_idmanaged) | any key | A playlist's rules |
| [`get_media_tracker`](#get_media_tracker) | [`GET /api/media-tracker`](api.md#get-apimedia-tracker) | any key | Your MediaTracker |
| [`get_notifications`](#get_notifications) | [`GET /api/notices`](api.md#get-apinotices) | any key | Your notifications |
| [`get_own_playlist`](#get_own_playlist) | [`GET /api/lists/{name}`](api.md#get-apilistsname) | any key | Show one of your own playlists |
| [`get_own_playlist_mix`](#get_own_playlist_mix) | [`GET /api/lists/{name}/mix`](api.md#get-apilistsnamemix) | any key | Show how a playlist fills itself |
| [`get_place`](#get_place) | [`GET /api/places/{video_id}`](api.md#get-apiplacesvideo_id) | any key | Where you are in a video |
| [`get_player_settings`](#get_player_settings) | [`GET /api/player`](api.md#get-apiplayer) | any key | Show your player settings |
| [`get_playing`](#get_playing) | [`GET /api/play/{name}`](api.md#get-apiplayname) | any key | Show what an address plays |
| [`get_playlist`](#get_playlist) | [`GET /api/playlists/{playlist_id}`](api.md#get-apiplaylistsplaylist_id) | any key | Show a playlist |
| [`get_title`](#get_title) | [`GET /api/titles/{video_id}`](api.md#get-apititlesvideo_id) | any key | Show a video's real title |
| [`get_title_settings`](#get_title_settings) | [`GET /api/title-settings`](api.md#get-apititle-settings) | any key | Your settings for real titles |
| [`get_video_censor`](#get_video_censor) | [`GET /api/censor/videos/{video_id}`](api.md#get-apicensorvideosvideo_id) | any key | Show what is censored in a video |
| [`get_video_kind`](#get_video_kind) | [`GET /api/kinds`](api.md#get-apikinds) | any key | Show what kind a video is |
| [`history_insights`](#history_insights) | [`GET /api/history/insights`](api.md#get-apihistoryinsights) | any key | Sum up the watch history |
| [`label_my_session`](#label_my_session) | [`POST /api/account/sessions/{session_id}/label`](api.md#post-apiaccountsessionssession_idlabel) | any key | Name one of your devices |
| [`link_own_playlist`](#link_own_playlist) | [`POST /api/lists/{name}/link`](api.md#post-apilistsnamelink) | any key | Keep a playlist in sync with YouTube |
| [`list_comments`](#list_comments) | [`GET /api/channel/comments`](api.md#get-apichannelcomments) | any key | List comments on your channel |
| [`list_edits`](#list_edits) | [`GET /api/edits`](api.md#get-apiedits) | any key | List your edits |
| [`list_history`](#list_history) | [`GET /api/history`](api.md#get-apihistory) | any key | List the watch history |
| [`list_history_videos`](#list_history_videos) | [`GET /api/history/videos`](api.md#get-apihistoryvideos) | any key | List watched videos with their counts |
| [`list_liked`](#list_liked) | [`GET /api/youtube/liked`](api.md#get-apiyoutubeliked) | any key | List liked videos |
| [`list_managed`](#list_managed) | [`GET /api/managed`](api.md#get-apimanaged) | any key | List managed playlists |
| [`list_my_sessions`](#list_my_sessions) | [`GET /api/account/sessions`](api.md#get-apiaccountsessions) | any key | Your signed-in devices |
| [`list_own_playlists`](#list_own_playlists) | [`GET /api/lists`](api.md#get-apilists) | any key | List your own playlists |
| [`list_playlists`](#list_playlists) | [`GET /api/playlists`](api.md#get-apiplaylists) | any key | List playlists |
| [`list_schedules`](#list_schedules) | [`GET /api/schedules`](api.md#get-apischedules) | any key | List your schedules |
| [`list_skipped`](#list_skipped) | [`GET /api/skipped`](api.md#get-apiskipped) | any key | List skipped videos |
| [`list_subscriptions`](#list_subscriptions) | [`GET /api/subscriptions`](api.md#get-apisubscriptions) | any key | List subscriptions |
| [`list_suggestions`](#list_suggestions) | [`GET /api/suggestions`](api.md#get-apisuggestions) | any key | Today's suggestions |
| [`list_team`](#list_team) | [`GET /api/team`](api.md#get-apiteam) | any key | List team |
| [`list_titles`](#list_titles) | [`GET /api/titles`](api.md#get-apititles) | any key | List real titles |
| [`list_trends`](#list_trends) | [`GET /api/suggestions/trends`](api.md#get-apisuggestionstrends) | any key | What you tend to add |
| [`list_unfinished`](#list_unfinished) | [`GET /api/unfinished`](api.md#get-apiunfinished) | any key | List videos to go on with |
| [`list_uploads`](#list_uploads) | [`GET /api/channel/uploads`](api.md#get-apichanneluploads) | any key | List your uploads |
| [`list_video_playlists`](#list_video_playlists) | [`GET /api/videos/{video_id}/playlists`](api.md#get-apivideosvideo_idplaylists) | any key | Show which playlists a video is in |
| [`list_videos`](#list_videos) | [`GET /api/library/videos`](api.md#get-apilibraryvideos) | any key | List videos |
| [`list_videos_censor`](#list_videos_censor) | [`GET /api/censor/videos`](api.md#get-apicensorvideos) | any key | Show how far the censoring of videos is |
| [`make_own_playlist_mix`](#make_own_playlist_mix) | [`POST /api/lists/{name}/mix/make`](api.md#post-apilistsnamemixmake) | any key | Make a playlist's mix anew |
| [`managed_log`](#managed_log) | [`GET /api/playlists/{playlist_id}/managed/log`](api.md#get-apiplaylistsplaylist_idmanagedlog) | any key | What was changed |
| [`mark_cut`](#mark_cut) | [`POST /api/censor/videos/{video_id}/mark`](api.md#post-apicensorvideosvideo_idmark) | any key | Say that something is no bad word |
| [`merge_playlists`](#merge_playlists) | [`POST /api/playlists/merge`](api.md#post-apiplaylistsmerge) | any key | Merge playlists |
| [`mint_api_key`](#mint_api_key) | [`POST /api/keys/self/mint`](api.md#post-apikeysselfmint) | any key | Make a short-lived key for an agent |
| [`move_in_own_playlist`](#move_in_own_playlist) | [`POST /api/lists/{name}/items/move`](api.md#post-apilistsnameitemsmove) | any key | Reorder a playlist of your own |
| [`move_in_playlist`](#move_in_playlist) | [`POST /api/playlists/{playlist_id}/videos/move`](api.md#post-apiplaylistsplaylist_idvideosmove) | any key | Reorder a playlist's videos |
| [`my_storage`](#my_storage) | [`GET /api/account/storage`](api.md#get-apiaccountstorage) | any key | Your storage |
| [`pin_video`](#pin_video) | [`POST /api/playlists/{playlist_id}/managed/pin`](api.md#post-apiplaylistsplaylist_idmanagedpin) | any key | Pin a video |
| [`preview_refresh`](#preview_refresh) | [`GET /api/playlists/{playlist_id}/managed/preview`](api.md#get-apiplaylistsplaylist_idmanagedpreview) | any key | Preview a refresh |
| [`queue_playlists`](#queue_playlists) | [`POST /api/play/{name}/queue`](api.md#post-apiplaynamequeue) | any key | Queue whole playlists |
| [`rate_videos`](#rate_videos) | [`POST /api/youtube/rate`](api.md#post-apiyoutuberate) | any key | Like or dislike videos |
| [`refresh_managed`](#refresh_managed) | [`POST /api/playlists/{playlist_id}/managed/refresh`](api.md#post-apiplaylistsplaylist_idmanagedrefresh) | any key | Refresh a playlist now |
| [`refresh_title_models`](#refresh_title_models) | [`POST /api/title-settings/keys/{name}/models`](api.md#post-apititle-settingskeysnamemodels) | any key | List an AI service's models again |
| [`remove_from_own_playlist`](#remove_from_own_playlist) | [`POST /api/lists/{name}/items/remove`](api.md#post-apilistsnameitemsremove) | any key | Remove videos from a playlist of your own |
| [`remove_from_playlist`](#remove_from_playlist) | [`POST /api/playlists/{playlist_id}/videos/remove`](api.md#post-apiplaylistsplaylist_idvideosremove) | any key | Remove videos from a playlist |
| [`rename_account`](#rename_account) | [`POST /api/account/rename`](api.md#post-apiaccountrename) | any key | Rename your account |
| [`rename_own_playlist_item`](#rename_own_playlist_item) | [`POST /api/lists/{name}/items/rename`](api.md#post-apilistsnameitemsrename) | any key | Name a direct link |
| [`restore_to_own_playlist`](#restore_to_own_playlist) | [`POST /api/lists/{name}/items/restore`](api.md#post-apilistsnameitemsrestore) | any key | Put videos back in a playlist of your own |
| [`retry_media_tracker`](#retry_media_tracker) | [`POST /api/media-tracker/{video_id}/retry`](api.md#post-apimedia-trackervideo_idretry) | any key | Send a title to MediaTracker again |
| [`revoke_my_other_sessions`](#revoke_my_other_sessions) | [`POST /api/account/sessions/revoke-others`](api.md#post-apiaccountsessionsrevoke-others) | any key | Sign out all your devices |
| [`revoke_my_session`](#revoke_my_session) | [`POST /api/account/sessions/{session_id}/revoke`](api.md#post-apiaccountsessionssession_idrevoke) | any key | Sign out one of your devices |
| [`revoke_my_session_bulk`](#revoke_my_session_bulk) | [`POST /api/bulk/account/sessions/revoke`](api.md#post-apibulkaccountsessionsrevoke) | any key | Sign out one of your devices, for many at once |
| [`say_video_taste`](#say_video_taste) | [`POST /api/taste/{video}`](api.md#post-apitastevideo) | any key | Say more or less like this |
| [`say_videos_taste`](#say_videos_taste) | [`POST /api/taste`](api.md#post-apitaste) | any key | Say more or less like these |
| [`scan_video`](#scan_video) | [`POST /api/censor/videos/{video_id}/scan`](api.md#post-apicensorvideosvideo_idscan) | any key | Look for bad words in a video |
| [`search_youtube`](#search_youtube) | [`GET /api/youtube/search`](api.md#get-apiyoutubesearch) | any key | Search YouTube |
| [`send_test_notification`](#send_test_notification) | [`POST /api/notices/test`](api.md#post-apinoticestest) | any key | Send a test notification |
| [`send_to_playlist`](#send_to_playlist) | [`POST /api/playlists/{playlist_id}/videos/send`](api.md#post-apiplaylistsplaylist_idvideossend) | any key | Move or copy videos to another playlist |
| [`set_censor_settings`](#set_censor_settings) | [`POST /api/censor/settings`](api.md#post-apicensorsettings) | any key | Change your bad words |
| [`set_channel_censor`](#set_channel_censor) | [`POST /api/censor/channels/{channel_id}`](api.md#post-apicensorchannelschannel_id) | any key | Set the censoring of a channel |
| [`set_managed_rules`](#set_managed_rules) | [`POST /api/playlists/{playlist_id}/managed/rules`](api.md#post-apiplaylistsplaylist_idmanagedrules) | any key | Change a playlist's rules |
| [`set_notifications`](#set_notifications) | [`POST /api/notices`](api.md#post-apinotices) | any key | Choose what you are told |
| [`set_own_playlist_mix`](#set_own_playlist_mix) | [`POST /api/lists/{name}/mix`](api.md#post-apilistsnamemix) | any key | Change how a playlist fills itself |
| [`set_own_playlist_stays`](#set_own_playlist_stays) | [`POST /api/lists/{name}/items/stays`](api.md#post-apilistsnameitemsstays) | any key | Say how long videos stay |
| [`set_own_playlist_timing`](#set_own_playlist_timing) | [`POST /api/lists/{name}/items/timing`](api.md#post-apilistsnameitemstiming) | any key | Say how long and when videos play |
| [`set_player_settings`](#set_player_settings) | [`POST /api/player`](api.md#post-apiplayer) | any key | Change your player settings |
| [`set_playlist_titles`](#set_playlist_titles) | [`POST /api/title-settings/playlists/{playlist}`](api.md#post-apititle-settingsplaylistsplaylist) | any key | Set real titles for a playlist |
| [`set_shortcuts`](#set_shortcuts) | [`POST /api/account/shortcuts`](api.md#post-apiaccountshortcuts) | any key | Change your keyboard shortcuts |
| [`set_theme`](#set_theme) | [`POST /api/account/theme`](api.md#post-apiaccounttheme) | any key | Pick your theme |
| [`set_themes`](#set_themes) | [`POST /api/account/themes`](api.md#post-apiaccountthemes) | any key | Replace your own themes |
| [`set_title`](#set_title) | [`POST /api/titles/{video_id}`](api.md#post-apititlesvideo_id) | any key | Say what a video's title is |
| [`set_title_settings`](#set_title_settings) | [`POST /api/title-settings`](api.md#post-apititle-settings) | any key | Change your settings for real titles |
| [`set_video_censor`](#set_video_censor) | [`POST /api/censor/videos/{video_id}`](api.md#post-apicensorvideosvideo_id) | any key | Set the censoring of a video |
| [`set_video_kind`](#set_video_kind) | [`POST /api/kinds`](api.md#post-apikinds) | any key | Say what kind a video is |
| [`set_video_volume`](#set_video_volume) | [`POST /api/volumes/{video_id}`](api.md#post-apivolumesvideo_id) | any key | Set the sound and captions of a video |
| [`set_videos_censor`](#set_videos_censor) | [`POST /api/censor/videos`](api.md#post-apicensorvideos) | any key | Set the censoring of many videos |
| [`set_videos_sound`](#set_videos_sound) | [`POST /api/volumes`](api.md#post-apivolumes) | any key | Set the sound and captions of many videos |
| [`skip_video`](#skip_video) | [`POST /api/lists/{name}/skip`](api.md#post-apilistsnameskip) | any key | Skip a video |
| [`sort_playlist`](#sort_playlist) | [`POST /api/playlists/{playlist_id}/sort`](api.md#post-apiplaylistsplaylist_idsort) | any key | Sort a playlist |
| [`split_playlist`](#split_playlist) | [`POST /api/playlists/{playlist_id}/split`](api.md#post-apiplaylistsplaylist_idsplit) | any key | Split a playlist |
| [`stop_edit`](#stop_edit) | [`POST /api/edits/{edit_id}/stop`](api.md#post-apieditsedit_idstop) | any key | Stop an edit |
| [`subscribe`](#subscribe) | [`POST /api/subscriptions/add`](api.md#post-apisubscriptionsadd) | any key | Subscribe to channels |
| [`sync_own_playlist`](#sync_own_playlist) | [`POST /api/lists/{name}/sync`](api.md#post-apilistsnamesync) | any key | Sync a playlist with YouTube now |
| [`test_media_tracker`](#test_media_tracker) | [`POST /api/media-tracker/test`](api.md#post-apimedia-trackertest) | any key | Test your MediaTracker |
| [`test_title_key`](#test_title_key) | [`POST /api/title-settings/keys/{name}/test`](api.md#post-apititle-settingskeysnametest) | any key | Test your own key for real titles |
| [`tidy_playlist`](#tidy_playlist) | [`POST /api/playlists/{playlist_id}/tidy`](api.md#post-apiplaylistsplaylist_idtidy) | any key | Clean up a playlist |
| [`undelete_own_playlist`](#undelete_own_playlist) | [`POST /api/lists/{name}/undelete`](api.md#post-apilistsnameundelete) | any key | Bring back a deleted playlist |
| [`undelete_schedule`](#undelete_schedule) | [`POST /api/schedules/{name}/undelete`](api.md#post-apischedulesnameundelete) | any key | Bring back a deleted schedule |
| [`undo_edit`](#undo_edit) | [`POST /api/edits/{edit_id}/undo`](api.md#post-apieditsedit_idundo) | any key | Undo an edit |
| [`undo_media_tracker`](#undo_media_tracker) | [`POST /api/media-tracker/{video_id}/undo`](api.md#post-apimedia-trackervideo_idundo) | any key | Put a title back in MediaTracker |
| [`undo_refresh`](#undo_refresh) | [`POST /api/playlists/{playlist_id}/managed/undo`](api.md#post-apiplaylistsplaylist_idmanagedundo) | any key | Undo a refresh |
| [`undo_skip`](#undo_skip) | [`POST /api/skipped/{video_id}/undo`](api.md#post-apiskippedvideo_idundo) | any key | Take back a skip |
| [`unqueue_playlists`](#unqueue_playlists) | [`POST /api/play/{name}/queue/remove`](api.md#post-apiplaynamequeueremove) | any key | Take playlists out of the queue |
| [`unsubscribe`](#unsubscribe) | [`POST /api/subscriptions/remove`](api.md#post-apisubscriptionsremove) | any key | Unsubscribe from channels |
| [`watch_time`](#watch_time) | [`GET /api/watched`](api.md#get-apiwatched) | any key | Watch time in all |
| [`whoami`](#whoami) | [`GET /api/me`](api.md#get-apime) | any key | Who am I |
| [`youtube_allowance`](#youtube_allowance) | [`GET /api/youtube/allowance`](api.md#get-apiyoutubeallowance) | any key | Today's YouTube allowance |
| [`youtube_status`](#youtube_status) | [`GET /api/youtube`](api.md#get-apiyoutube) | any key | YouTube connection |
| [`youtube_sync`](#youtube_sync) | [`POST /api/youtube/sync`](api.md#post-apiyoutubesync) | any key | Sync now |

## add_to_own_playlist

Adds YouTube videos and direct links, in the order given. In a daily playlist the first ones of a new day send the day before's away. The server never opens a direct link; the browser plays it.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/add`](api.md#post-apilistsnameitemsadd) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `queued` | boolean | no |  | Only to be played soon, with where next or queue: in a daily playlist these do not count as the new day's videos. |
| `stays` | string | no | one of ``, `keep`, `watched`, `today` | How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does. |
| `videos` | array of object | yes |  |  |
| `videos[].channel` | string | no | at most 300 characters |  |
| `videos[].link` | string | yes | 1 to 2000 characters | A YouTube video's id or link, or a direct https link to a sound or video file. |
| `videos[].title` | string | no | at most 300 characters | For what is not in the library. Worked out when left out. |
| `where` | string | no | one of ``, `top`, `next`, `queue`, `end`, `sorted` | next: right after the one playing. queue: after the one playing and what is queued behind it. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as empty when it is in none. Empty: today's videos before the keepers in a daily playlist, or else the end. |

## add_to_playlist

Adds videos to a playlist on YouTube, in the order given.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/videos/add`](api.md#post-apiplaylistsplaylist_idvideosadd) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `top` | boolean | no |  | Put them at the top, below the pinned ones, rather than at the end. |
| `videos` | array of string | yes |  | Video ids. One that is in the playlist already is left out. |
| `where` | string | no | one of ``, `usual`, `top`, `end`, `sorted` | usual: where the app itself puts new videos, at the top of a managed playlist below the pinned ones, or else the end. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as usual when it is in none. Empty: as top says. |

## admin_cancel_login_link

Void an account's live login link without making a new one: a link that went somewhere it should not have. Devices it already signed in stay signed in; admin_revoke_access ends those too. Answers with removed: 0 or 1.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/cancel-login-link`](api.md#post-apiadminusersuser_idcancel-login-link) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_cancel_login_link_bulk

Runs admin_cancel_login_link once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/cancel-login-link`](api.md#post-apibulkadminuserscancel-login-link) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_copy_user_data

Copies what from_user_id made in the app (its themes and shortcuts, its files, and the app's own records) to user_id, as new records, in one step: all of it or none. Sessions, API keys, login and invite links, webhooks, the password, the PIN and two-factor are never copied. Themes and shortcuts are copied only to an account with none of its own. 409 when either account is the owner, an owner seat or a service account; the owner rule applies to both accounts. dry_run says what would be copied and writes nothing.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/copy-from`](api.md#post-apiadminusersuser_idcopy-from) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | no |  | Say what would be copied, and write nothing. |
| `from_user_id` | integer | yes | at least 1 | The account whose data is copied. user_id, in the path, receives the copy. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the target already has: suffix (the default) copies it with " (from <source's name>)" added; merge puts its items into the target's record of that name where the part supports it, and is suffix elsewhere; skip leaves it out. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_create_invite_link

One link for a group: each person who opens it joins as a new account with role (user, the default, or viewer), up to max_uses people, for days days. Answers with join_url (shown only now) and the link's details. Revoking or deleting this API key switches the link off.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links`](api.md#post-apiadmininvite-links) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | yes | 1 to 365 |  |
| `label` | string | yes | 1 to 80 characters |  |
| `max_uses` | integer | yes | 1 to 1000 |  |
| `role` | string | no | one of `user`, `viewer`; default `user` | The role each person who joins gets: user, or viewer (reads only). |

## admin_create_mirror

Copies what from_user_id makes in the app to to_user_id, and keeps the copies current: new records, changes and deletes follow within about a minute. two_way mirrors to_user_id's back as well; when a record changed on both sides, the later change wins. Records that arrived through a mirror are never mirrored onward. The parts are copy-from's (themes and shortcuts are not mirrored); the refusals are copy-from's, plus 409 when the two accounts already have a mirror. The first sync runs now, and the reply carries its report.

|  |  |
|---|---|
| Route | [`POST /api/admin/mirrors`](api.md#post-apiadminmirrors) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `from_user_id` | integer | yes | at least 1 | The account whose data is mirrored. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the other account already has: suffix (the default) copies it with " (from <name>)" added; skip leaves it out. merge is suffix here. |
| `to_user_id` | integer | yes | at least 1 | The account that receives the copies. |
| `two_way` | boolean | no |  | Mirror to_user_id's data back to from_user_id too. When a record changed on both sides, the later change wins. |

## admin_create_user

Make a new account and its first login link, to hand to the person. role is admin, user or viewer (reads only). account_expires_at, when given, is when the account stops working. Answers with user_id and the link. Answers with login_url (open it to sign in; it works once unless max_uses says otherwise), expires_at and max_uses. Any older link the account could still use stops working; its signed-in devices stay signed in. Revoking or deleting this API key voids the link while it is unused, and signs out every device it signed in.

|  |  |
|---|---|
| Route | [`POST /api/admin/users`](api.md#post-apiadminusers) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account_expires_at` | string (date-time) or null | no |  | When the account stops working (RFC 3339). Left out: never. expires_in_minutes is the login link's expiry, not this. |
| `display_name` | string | yes | 1 to 80 characters |  |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `kind` | string | no | one of `person`, `service`; default `person` | person, the default. service is refused (403 service_account): a service account is made by Connect on the owner's API keys screen. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |

## admin_create_view_link

A link that shows the account to whoever opens it, read-only, with no sign-in: what the person sees, minus their sign-in settings. It lasts 7 days and any number of visits unless you say otherwise. The owner rule applies; an owner seat and a service account have none. The path is shown only now.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/view-links`](api.md#post-apiadminusersuser_idview-links) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | no |  | Open the view as soon as the link is visited, without the visitor pressing Open view. Needs max_uses 0 (unlimited). Default false. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default 10080 (7 days). |
| `label` | string | no | at most 80 characters | What the link is for, shown in the list of links. At most 80 characters. |
| `max_uses` | integer or null | no | 0 to 1000 | Visits the link allows: 1-1000, or 0 (the default) for unlimited. |
| `show_banner` | boolean | no |  | Show the visitor a banner saying whose account this is, read-only, with a Stop viewing button. Default false: the view is read-only either way, with nothing saying so. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_delete_invite_link

Take an invite link off the list and stop it working. The accounts it made stay. admin_restore_invite_link undoes it for a few minutes.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/delete`](api.md#post-apiadmininvite-linkslink_iddelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

## admin_delete_invite_link_bulk

Runs admin_delete_invite_link once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/invite-links/delete`](api.md#post-apibulkadmininvite-linksdelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_delete_mirror

The mirror stops. Its copies stay, as ordinary records of the account they are in, unless remove_copies is true.

|  |  |
|---|---|
| Route | [`POST /api/admin/mirrors/{mirror_id}/delete`](api.md#post-apiadminmirrorsmirror_iddelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror_id` | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |
| `remove_copies` | boolean | no |  | Delete the copies the mirror made too. Without it they stay, as ordinary records of the account they are in. |

## admin_delete_user

Remove an account for good, with its sessions, login link and API keys. Cannot be undone: admin_set_user_disabled is the reversible version. Only the owner deletes an admin; nobody deletes the owner or themselves.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/delete`](api.md#post-apiadminusersuser_iddelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_delete_user_bulk

Runs admin_delete_user once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/delete`](api.md#post-apibulkadminusersdelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |

## admin_get_theme_defaults

The theme list everyone without their own list sees. themes is null while the built-in ones apply.

|  |  |
|---|---|
| Route | [`GET /api/admin/theme-defaults`](api.md#get-apiadmintheme-defaults) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## admin_list_files

Every account's files, a page at a time, with whose each one is (user_id, user_name). next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/admin/files`](api.md#get-apiadminfiles) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of `asc`, `desc` | Default asc. |
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no |  | Keep files whose name or owner contains this, in any case. |
| `sort` | string | no | one of `name`, `user_name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |

## admin_list_invite_links

Group invite links, a page at a time: label, places used and left, expiry, and whether each still works. The links themselves are never shown again after creation. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/admin/invite-links`](api.md#get-apiadmininvite-links) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of `asc`, `desc` | Default asc. |
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no |  | Keep links whose label or maker contains this, in any case. |
| `sort` | string | no | one of `label`, `used`, `expires_at` | Field to sort the whole list by. Rows without it go last. |

## admin_list_mirrors

Every mirror, or with user_id only those that account is on, with each one's last sync, its report and any error.

|  |  |
|---|---|
| Route | [`GET /api/admin/mirrors`](api.md#get-apiadminmirrors) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `user_id` | integer | no | at least 0 | Only the mirrors this account is on, either side. |

## admin_list_user_sessions

Where an account is signed in: every session, with when it started and was last seen. Addresses are shown to the owner and service accounts only. Nobody sees the owner's, and only the owner sees another admin's.

|  |  |
|---|---|
| Route | [`GET /api/admin/users/{user_id}/sessions`](api.md#get-apiadminusersuser_idsessions) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_list_users

Accounts, a page at a time, including disabled ones, with each one's role and which is the owner. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/admin/users`](api.md#get-apiadminusers) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of `asc`, `desc` | Default asc. |
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no |  | Keep accounts whose name or username contains this, in any case. |
| `sort` | string | no | one of `display_name`, `role`, `disabled`, `created_at` | Field to sort the whole list by. Rows without it go last. |

## admin_list_view_links

The account's view links, newest first, with what each allows and whether it still opens the account. Revoked and expired ones stay listed for 30 days.

|  |  |
|---|---|
| Route | [`GET /api/admin/users/{user_id}/view-links`](api.md#get-apiadminusersuser_idview-links) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_reissue_login

For someone who lost their device or their link: a fresh login link for their account. Answers with login_url (open it to sign in; it works once unless max_uses says otherwise), expires_at and max_uses. Any older link the account could still use stops working; its signed-in devices stay signed in. Revoking or deleting this API key voids the link while it is unused, and signs out every device it signed in.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/reissue-login`](api.md#post-apiadminusersuser_idreissue-login) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_rename_invite_link

Change the label people see on an invite link's join page (1-80 characters). expect, when given, is the label you think it has now.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/rename`](api.md#post-apiadmininvite-linkslink_idrename) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expect` | string or null | no |  | The label you think it has. Answers 409 if it has another. |
| `label` | string | yes | 1 to 80 characters | 1-80 characters. |
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

## admin_rename_user

Change another account's display name (1-80 characters). Only the owner, or an instance admin, renames an admin. expect, when given, is the name you think it has now; if it changed meanwhile the rename is refused with the current name.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/rename`](api.md#post-apiadminusersuser_idrename) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes | 1 to 80 characters | 1-80 characters. |
| `expect` | string or null | no |  | The name you think they have. Answers 409 if it is another. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_reset_two_factor

For someone who lost both their phone and their recovery codes: switches their two-factor sign-in off so a login link lets them in again. Only the owner resets an admin's; the owner's is reset from a shell.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/reset-two-factor`](api.md#post-apiadminusersuser_idreset-two-factor) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_reset_two_factor_bulk

Runs admin_reset_two_factor once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/reset-two-factor`](api.md#post-apibulkadminusersreset-two-factor) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_restore_invite_link

Bring back an invite link deleted in the last few minutes, working as before. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/restore`](api.md#post-apiadmininvite-linkslink_idrestore) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

## admin_restore_invite_link_bulk

Runs admin_restore_invite_link once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/invite-links/restore`](api.md#post-apibulkadmininvite-linksrestore) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_revoke_access

For an account that may be compromised: ends every session and voids its live login link and every API key it holds, at once. The account stays enabled; admin_reissue_login lets its owner back in. The owner and your own account cannot be revoked.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/revoke-access`](api.md#post-apiadminusersuser_idrevoke-access) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_revoke_access_bulk

Runs admin_revoke_access once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/revoke-access`](api.md#post-apibulkadminusersrevoke-access) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_revoke_invite_link

Stop an invite link from letting anyone else join or sign in through it. Accounts it already made keep working. Cannot be switched back on.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/revoke`](api.md#post-apiadmininvite-linkslink_idrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

## admin_revoke_invite_link_bulk

Runs admin_revoke_invite_link once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/invite-links/revoke`](api.md#post-apibulkadmininvite-linksrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_revoke_user_session

End one of an account's sessions, rather than all of them with admin_revoke_access.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/sessions/{session_id}/revoke`](api.md#post-apiadminusersuser_idsessionssession_idrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_revoke_user_session_bulk

Runs admin_revoke_user_session once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/sessions/revoke`](api.md#post-apibulkadminuserssessionsrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_revoke_view_link

The link stops working, and every view it has open ends. The owner rule applies.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/view-links/{link_id}/revoke`](api.md#post-apiadminusersuser_idview-linkslink_idrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link_id` | string | yes | 1 to 64 characters | The link's id, from the list of the account's view links. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_set_invite_link_limits

Set how many people the link may take in (never fewer than have joined) and, when days is given, a new expiry counted from now. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/limits`](api.md#post-apiadmininvite-linkslink_idlimits) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer or null | no | 1 to 365 | Counted from now. Leave out to keep the expiry. |
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `max_uses` | integer | yes | 1 to 1000 | Not fewer than have joined. |

## admin_set_theme_defaults

Replace the theme list everyone without their own list sees, 1 to 40 themes in the Theme schema of the API reference. null puts the built-in themes back.

|  |  |
|---|---|
| Route | [`POST /api/admin/theme-defaults`](api.md#post-apiadmintheme-defaults) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `themes` | array of object or null | no |  | 1 to 40 themes. null goes back to the built-in ones. |
| `themes[].accent` | string | yes |  | The main color: what you can press. |
| `themes[].background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].button` | object or null | no |  | How the theme's buttons look. A choice left out is the default (rounded, normal, raised, normal). |
| `themes[].button.case` | string | no | one of `normal`, `upper` |  |
| `themes[].button.depth` | string | no | one of `flat`, `raised`, `glossy` |  |
| `themes[].button.shape` | string | no | one of `square`, `soft`, `rounded`, `pill` |  |
| `themes[].button.weight` | string | no | one of `normal`, `medium`, `bold` |  |
| `themes[].dark` | object or null | no |  | A light theme's colors for dark mode, kept while it is light. Switching the theme to dark swaps them in. A light theme's light (or a dark theme's dark) is dropped. |
| `themes[].dark.accent` | string | yes |  | The main color: what you can press. |
| `themes[].dark.background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].dark.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].dark.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].dark.surface` | string | no |  | Cards. Left out: the mode's own. |
| `themes[].id` | string | yes |  | Lower-case letters, digits, - and _, up to 32. |
| `themes[].light` | object or null | no |  | A dark theme's colors for light mode, kept while it is dark. Switching the theme to light swaps them in. |
| `themes[].light.accent` | string | yes |  | The main color: what you can press. |
| `themes[].light.background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].light.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].light.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].light.surface` | string | no |  | Cards. Left out: the mode's own. |
| `themes[].mode` | string | yes | one of `light`, `dark` |  |
| `themes[].name` | string | yes |  | 1 to 60 characters. |
| `themes[].overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].surface` | string | no |  | Cards. Left out: the mode's own. |

## admin_set_user_disabled

Switch an account off (disabled: true) or back on (false). Disabling signs it out everywhere and voids its live login link; its API keys stop working while it is off. Reversible. The owner and your own account cannot be disabled.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/disabled`](api.md#post-apiadminusersuser_iddisabled) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `disabled` | boolean | yes |  |  |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_set_user_disabled_bulk

Runs admin_set_user_disabled once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/disabled`](api.md#post-apibulkadminusersdisabled) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].disabled` | boolean | no |  |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.disabled` | boolean | no |  |  |

## admin_set_user_expiry

expires_at is when the account stops working (RFC 3339), or null for never. Once it passes the account counts as disabled: sign-in, its sessions and its keys stop, and housekeeping disables it and revokes its access. A later expiry does not re-enable an account housekeeping already disabled. It must be in the future. The owner's account never expires, nobody sets their own, and only the owner sets an admin's.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/expiry`](api.md#post-apiadminusersuser_idexpiry) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | When the account stops working (RFC 3339), or null for never. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_set_user_role

Make an account an admin, an ordinary user, or a viewer, who may read but change nothing. Only the owner takes an admin's rights away; the owner is always an admin, and nobody changes their own role. Becoming an admin ends the account's sessions and live login link. Inside an instance, only the owner makes or unmakes an instance_admin, and an instance_admin may take an admin's rights away.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/role`](api.md#post-apiadminusersuser_idrole) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_set_user_role_bulk

Runs admin_set_user_role once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/users/role`](api.md#post-apibulkadminusersrole) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |

## admin_set_user_theme

Put one theme (the Theme schema) on another account and make it the one it uses. It starts from the list the account sees now (its own, else the defaults, else the built-in ones), replaces the theme with the same id or adds it at the end (at most 40), and saves that as the account's own list. Only the owner does this to an admin, and nobody to the owner.

|  |  |
|---|---|
| Route | [`POST /api/admin/users/{user_id}/theme`](api.md#post-apiadminusersuser_idtheme) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `theme` | object | yes |  | The theme to put on the account and make its pick, in the Theme schema. One with the same id replaces it. |
| `theme.accent` | string | yes |  | The main color: what you can press. |
| `theme.background` | string | no |  | The page. Left out: the mode's own. |
| `theme.button` | object or null | no |  | How the theme's buttons look. A choice left out is the default (rounded, normal, raised, normal). |
| `theme.button.case` | string | no | one of `normal`, `upper` |  |
| `theme.button.depth` | string | no | one of `flat`, `raised`, `glossy` |  |
| `theme.button.shape` | string | no | one of `square`, `soft`, `rounded`, `pill` |  |
| `theme.button.weight` | string | no | one of `normal`, `medium`, `bold` |  |
| `theme.dark` | object or null | no |  | A light theme's colors for dark mode, kept while it is light. Switching the theme to dark swaps them in. A light theme's light (or a dark theme's dark) is dropped. |
| `theme.dark.accent` | string | yes |  | The main color: what you can press. |
| `theme.dark.background` | string | no |  | The page. Left out: the mode's own. |
| `theme.dark.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `theme.dark.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `theme.dark.surface` | string | no |  | Cards. Left out: the mode's own. |
| `theme.id` | string | yes |  | Lower-case letters, digits, - and _, up to 32. |
| `theme.light` | object or null | no |  | A dark theme's colors for light mode, kept while it is dark. Switching the theme to light swaps them in. |
| `theme.light.accent` | string | yes |  | The main color: what you can press. |
| `theme.light.background` | string | no |  | The page. Left out: the mode's own. |
| `theme.light.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `theme.light.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `theme.light.surface` | string | no |  | Cards. Left out: the mode's own. |
| `theme.mode` | string | yes | one of `light`, `dark` |  |
| `theme.name` | string | yes |  | 1 to 60 characters. |
| `theme.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `theme.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `theme.surface` | string | no |  | Cards. Left out: the mode's own. |
| `user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

## admin_storage

How many bytes everyone's files use together, and this instance's storage limit (0 for none).

|  |  |
|---|---|
| Route | [`GET /api/admin/storage`](api.md#get-apiadminstorage) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## admin_switch_on_invite_link

Undo admin_revoke_invite_link: anyone still holding the link can use it again. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Route | [`POST /api/admin/invite-links/{link_id}/switch-on`](api.md#post-apiadmininvite-linkslink_idswitch-on) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

## admin_switch_on_invite_link_bulk

Runs admin_switch_on_invite_link once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/admin/invite-links/switch-on`](api.md#post-apibulkadmininvite-linksswitch-on) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## admin_sync_mirror

Runs the mirror's sync now and answers with it; the sync also runs on its own every 30 seconds or so.

|  |  |
|---|---|
| Route | [`POST /api/admin/mirrors/{mirror_id}/sync`](api.md#post-apiadminmirrorsmirror_idsync) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror_id` | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |

## answer_suggestion

Yes adds a suggested video right away: to a managed playlist on YouTube, below the pinned ones, or with list to one of your own playlists in the app. No hides it for good. Both teach the ranking what you like (GET /api/suggestions/trends).

|  |  |
|---|---|
| Route | [`POST /api/suggestions/answer`](api.md#post-apisuggestionsanswer) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | boolean | no |  | With yes: it was added to a playlist some other way, so only remember the answer. |
| `list` | string | no | at most 100 characters | Instead of playlist_id: one of the app's own playlists, by its id or address, from GET /api/lists (list_own_playlists over MCP). |
| `passed` | array of string | no |  | Suggestions the person saw above this one and left unanswered. They stay on offer, and count a little toward what is not added. Leave it out unless a person looked at them. |
| `playlist_id` | string | no | at most 64 characters | A managed playlist's id. Empty is your main one. |
| `video_id` | string | yes |  |  |
| `where` | string | no | one of ``, `top`, `end` | Where in the playlist it goes. Empty: where the app itself puts new videos. |
| `yes` | boolean | yes |  | Yes adds it to the playlist right away. No never offers it again. |

## cancel_my_login_link

Void your account's live login link without making a new one. Devices it already signed in stay signed in. Answers with removed: 0 or 1.

|  |  |
|---|---|
| Route | [`POST /api/account/login-link/cancel`](api.md#post-apiaccountlogin-linkcancel) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## clear_watch_time

Deletes your whole history in this app and the progress of every video you have watched, with your place in it. It cannot be undone. Nothing on YouTube changes, so a connected browser extension brings back what is still on your YouTube history page.

|  |  |
|---|---|
| Route | [`POST /api/watched/clear`](api.md#post-apiwatchedclear) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## create_my_login_link

A link that signs your own account in on a browser or another device. An API key may ask only if your account let it, from a browser session (POST /api/keys/{key_id}/sign-in); its link works once, for at most 15 minutes. Only works if this key was allowed to make sign-in links, on the API keys card. Answers with login_url (open it to sign in; it works once, for at most 15 minutes), expires_at and max_uses. Any older link the account could still use stops working; its signed-in devices stay signed in. Revoking or deleting this API key voids the link while it is unused, and signs out every device it signed in.

|  |  |
|---|---|
| Route | [`POST /api/account/login-link`](api.md#post-apiaccountlogin-link) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |

## create_own_playlist

Makes a playlist in this app, empty or with the videos of one on YouTube. YouTube is not changed.

|  |  |
|---|---|
| Route | [`POST /api/lists`](api.md#post-apilists) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `copy_of` | string | no | at most 200 characters | The id or slug of a YouTube playlist whose videos to put in it. In a daily playlist, what was added there in the last 2 days is today's, and the rest are keepers. |
| `kind` | string | no | one of `daily`, `watch`, `keep`; default `keep` | daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself. |
| `name` | string | yes | 1 to 150 characters |  |

## create_playlist

Makes a playlist on YouTube, with videos in it if you name some. Like every edit it is made in the background: GET /api/edits/{edit_id} (get_edit over MCP) says how far it is.

|  |  |
|---|---|
| Route | [`POST /api/playlists`](api.md#post-apiplaylists) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `description` | string | no | at most 5000 characters |  |
| `privacy` | string | no | one of `public`, `unlisted`, `private`; default `private` |  |
| `title` | string | yes | 1 to 150 characters |  |
| `videos` | array of string | no |  | Video ids to put in it, in order. |

## create_schedule

For example an hour of one playlist, an hour of another, and then a third until it runs out.

|  |  |
|---|---|
| Route | [`POST /api/schedules`](api.md#post-apischedules) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `cut` | boolean | no |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `name` | string | yes | 1 to 150 characters |  |
| `parts` | array of object | yes |  | In the order they play. |
| `parts[].at` | string | no |  | The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over. |
| `parts[].list` | string | yes | 1 to 100 characters | The playlist, by id or address. |
| `parts[].seconds` | integer | no | 0 to 86400 | How long it plays, counting only what was really played. 0: until its videos run out. |
| `repeat` | boolean | no |  | Whether it begins again after its last part. |
| `slug` | string | no | at most 60 characters | Its address, like default-mix: it plays at /play/{slug}. Empty: from its name. |

## delete_own_playlist

It can be brought back for 30 days. Its videos keep their history and places.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/delete`](api.md#post-apilistsnamedelete) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## delete_schedule

Its playlists stay. It can be brought back for 30 days.

|  |  |
|---|---|
| Route | [`POST /api/schedules/{name}/delete`](api.md#post-apischedulesnamedelete) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## edit_own_playlist

Changes its name, address, kind or settings. What is not sent stays.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/edit`](api.md#post-apilistsnameedit) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clear_watched` | boolean or null | no |  |  |
| `follow` | string or null | no | at most 200 characters | A YouTube playlist whose new videos go in here too, by id or slug. Empty stops it. |
| `kind` | string or null | no | one of `daily`, `watch`, `keep` | daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself. |
| `lock` | boolean or null | no |  | Whether the player locks once this playlist plays. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `percent` | integer or null | no | 10 to 100 | How much has to be played to count as watched. |
| `player` | object or null | no |  | The player's settings while it plays. An empty one goes back to your own settings. |
| `player.buttons` | string or null | no | one of ``, `over`, `fold`, `always` | over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over. |
| `player.captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `player.censor` | string or null | no | one of ``, `on`, `off` | Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off. |
| `player.design` | string or null | no | one of ``, `calm`, `bar`, `big` | How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm. |
| `player.effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `player.fullscreen` | string or null | no | one of ``, `on`, `off` | Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on. |
| `player.history` | string or null | no | one of ``, `on`, `off` | off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on. |
| `player.notices` | string or null | no | one of ``, `on`, `off` | Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on. |
| `player.together` | string or null | no | one of ``, `on`, `off` | Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on. |
| `player.volume` | string or null | no |  | How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first. |
| `slug` | string | no | at most 60 characters | Its new address, like sleep-mix. An icon or bookmark of the old one stops working. |
| `title` | string or null | no | 1 to 150 characters | Its new name. The address stays. |

## edit_playlist

Changes a playlist's title, description or privacy on YouTube. What is not sent stays.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/edit`](api.md#post-apiplaylistsplaylist_idedit) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `description` | string or null | no | at most 5000 characters |  |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `privacy` | string or null | no | one of `public`, `unlisted`, `private` |  |
| `title` | string or null | no | 1 to 150 characters |  |

## edit_schedule

Changes its name, address, parts or settings. What is not sent stays.

|  |  |
|---|---|
| Route | [`POST /api/schedules/{name}/edit`](api.md#post-apischedulesnameedit) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `cut` | boolean or null | no |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `parts` | array of object or null | no |  | All of its parts, in place of the ones it has. |
| `parts[].at` | string | no |  | The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over. |
| `parts[].list` | string | yes | 1 to 100 characters | The playlist, by id or address. |
| `parts[].seconds` | integer | no | 0 to 86400 | How long it plays, counting only what was really played. 0: until its videos run out. |
| `repeat` | boolean or null | no |  | Whether it begins again after its last part. |
| `slug` | string | no | at most 60 characters | Its new address. An icon or bookmark of the old one stops working. |
| `title` | string or null | no | 1 to 150 characters | Its new name. The address stays. |

## explain_skip

The mixes learn from it.

|  |  |
|---|---|
| Route | [`POST /api/skipped/{video_id}/why`](api.md#post-apiskippedvideo_idwhy) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  |  |
| `why` | string | yes | one of ``, `not_now`, `mood`, `seen`, `long`, `dull`, `never` | not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again. |

## files_delete

Move one of your files to the bin. It can be restored for ten minutes; after that it is gone. files_restore brings it back.

|  |  |
|---|---|
| Route | [`POST /api/files/{file_id}/delete`](api.md#post-apifilesfile_iddelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

## files_delete_bulk

Runs files_delete once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/files/delete`](api.md#post-apibulkfilesdelete) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## files_download_url

The address of one of your files. GET it over HTTP with the same Authorization: Bearer header this MCP connection uses; the bytes do not come through MCP.

|  |  |
|---|---|
| Route | [`GET /api/files/{file_id}/download`](api.md#get-apifilesfile_iddownload) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

## files_finish_upload

Seal an upload once every piece has arrived; the file is then ready to download. Asked again, it answers the same. If pieces are missing it says how many arrived (received).

|  |  |
|---|---|
| Route | [`POST /api/files/{file_id}/finish`](api.md#post-apifilesfile_idfinish) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

## files_get

One file: its details, and for an unfinished upload how many pieces have arrived (received), which is where to resume.

|  |  |
|---|---|
| Route | [`GET /api/files/{file_id}`](api.md#get-apifilesfile_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

## files_list

Your uploaded files, a page at a time: id, name, type, size, state (always ready: a file still uploading is not listed) and when. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/files`](api.md#get-apifiles) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of `asc`, `desc` | Default asc. |
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no |  | Keep files whose name contains this, in any case. |
| `sort` | string | no | one of `name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |

## files_rename

Give one of your files a new name. expect, when given, is the name you think it has now; a rename made meanwhile is refused with the current name.

|  |  |
|---|---|
| Route | [`POST /api/files/{file_id}/rename`](api.md#post-apifilesfile_idrename) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `name` | string | yes |  | Cleaned like an upload's name. 1-255 bytes. |

## files_restore

Bring back a file you deleted, while it is still in the bin and your storage quota has room.

|  |  |
|---|---|
| Route | [`POST /api/files/{file_id}/restore`](api.md#post-apifilesfile_idrestore) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

## files_restore_bulk

Runs files_restore once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/files/restore`](api.md#post-apibulkfilesrestore) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## files_start_upload

Reserve room for a file and get where to send it. The bytes do not go through MCP: POST each piece of chunk_bytes bytes (the last may be shorter), in order from index 0, as the raw body (Content-Type: application/octet-stream) to chunk_url with {index} filled in and the same Authorization: Bearer header this MCP connection uses. curl is a shell recipe that does all of it. Then call files_finish_upload.

|  |  |
|---|---|
| Route | [`POST /api/files`](api.md#post-apifiles) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `size` | integer | yes | at least 0 |  |
| `type` | string | no |  | Shown in the list. Downloads are always application/octet-stream. |

## find_title

Takes every step again, with the AI if one is set up and today's lookups are not used up. It can take a minute. A title of your own stays in use.

|  |  |
|---|---|
| Route | [`POST /api/titles/{video_id}/find`](api.md#post-apititlesvideo_idfind) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## forget_answer

Forgets your answer to a suggestion, so it can be offered again. A video you said yes to stays in its playlist.

|  |  |
|---|---|
| Route | [`POST /api/suggestions/forget`](api.md#post-apisuggestionsforget) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  |  |

## get_censor_settings

Which words are censored for you and what is said instead.

|  |  |
|---|---|
| Route | [`GET /api/censor/settings`](api.md#get-apicensorsettings) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## get_channel_censor

What you said about all its videos.

|  |  |
|---|---|
| Route | [`GET /api/censor/channels/{channel_id}`](api.md#get-apicensorchannelschannel_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |

## get_edit

How far one edit is, and each of its changes.

|  |  |
|---|---|
| Route | [`GET /api/edits/{edit_id}`](api.md#get-apieditsedit_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit_id` | string | yes |  |  |

## get_history_video

Every time you watched one video: each playing, how many there were and on how many days, how far you got, the time spent, and the playings per month.

|  |  |
|---|---|
| Route | [`GET /api/history/videos/{video_id}`](api.md#get-apihistoryvideosvideo_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## get_managed

Whether the app looks after a playlist, its rules, and where its refreshing stands.

|  |  |
|---|---|
| Route | [`GET /api/playlists/{playlist_id}/managed`](api.md#get-apiplaylistsplaylist_idmanaged) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## get_media_tracker

Whether the films and TV episodes you finish are marked watched in your MediaTracker, and what became of the last ones.

|  |  |
|---|---|
| Route | [`GET /api/media-tracker`](api.md#get-apimedia-tracker) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## get_notifications

What you are told on your phone when one of your playlists starts, stops or finishes, and which services are set up for it. One playlist is switched on or off in its player settings (notices).

|  |  |
|---|---|
| Route | [`GET /api/notices`](api.md#get-apinotices) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## get_own_playlist

A playlist and its videos in order, a page at a time.

|  |  |
|---|---|
| Route | [`GET /api/lists/{name}`](api.md#get-apilistsname) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## get_own_playlist_mix

The mix of one of your own playlists: its steps, and what your watching taught it. A count, size or channel that is 0 or empty follows what was learned.

|  |  |
|---|---|
| Route | [`GET /api/lists/{name}/mix`](api.md#get-apilistsnamemix) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## get_place

Where to open a video, and the places it was left at. An accidental jump does not move the spot: it stays until the new place has played for 20 seconds.

|  |  |
|---|---|
| Route | [`GET /api/places/{video_id}`](api.md#get-apiplacesvideo_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## get_player_settings

How the player behaves for you, on all your devices. A playlist of your own can have other settings, and a video its own volume, captions and sound: those come first.

|  |  |
|---|---|
| Route | [`GET /api/player`](api.md#get-apiplayer) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## get_playing

Which playlist is on at a playlist's or schedule's address, how far that part is, and what waits behind it. Changes nothing.

|  |  |
|---|---|
| Route | [`GET /api/play/{name}`](api.md#get-apiplayname) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## get_playlist

A playlist and its videos in order, a page at a time.

|  |  |
|---|---|
| Route | [`GET /api/playlists/{playlist_id}`](api.md#get-apiplaylistsplaylist_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## get_title

What the app found for one video, and why it thinks so.

|  |  |
|---|---|
| Route | [`GET /api/titles/{video_id}`](api.md#get-apititlesvideo_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## get_title_settings

Your words for the AI, your own settings and keys, what you have from the owner, and which playlists show real titles for every video or for none. Keys are never shown.

|  |  |
|---|---|
| Route | [`GET /api/title-settings`](api.md#get-apititle-settings) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## get_video_censor

Whether bad words are censored in it for you, and where they are, by your own words. The words are found by listening to it, which has to be asked for once: see POST /api/censor/videos/{video_id}/scan.

|  |  |
|---|---|
| Route | [`GET /api/censor/videos/{video_id}`](api.md#get-apicensorvideosvideo_id) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | string | no | at most 100 characters | The id or address of the playlist of yours that it plays in. |
| `video_id` | string | yes |  | The id of a video on YouTube. |

## get_video_kind

What the mixes take a video for, such as a vlog or a podcast, and why.

|  |  |
|---|---|
| Route | [`GET /api/kinds`](api.md#get-apikinds) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video` | string | no |  | A video's id. |

## history_insights

What your watch history adds up to: playings, videos, rewatches, channels and time spent, the busiest day and streaks, playings per month and by hour of the week, and the most watched videos and channels.

|  |  |
|---|---|
| Route | [`GET /api/history/insights`](api.md#get-apihistoryinsights) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `kind` | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `since` | string | no |  | From this day, as 2026-12-31. |
| `tz_offset` | integer | no | -900 to 900 | Minutes your clock is ahead of UTC, for the hours of the day: 60 in Paris in winter, -300 in New York. |
| `until` | string | no |  | To this day, as 2026-12-31. |

## label_my_session

Give one of your devices a name (at most 80 characters; empty clears it). expect, when given, is the name you think it has now.

|  |  |
|---|---|
| Route | [`POST /api/account/sessions/{session_id}/label`](api.md#post-apiaccountsessionssession_idlabel) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `label` | string | yes | at most 80 characters | At most 80 characters. |
| `session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

## link_own_playlist

From then on, what is added, removed or moved is carried over, both ways or one way. It starts by adding what the other side does not have, and removes nothing. After that a video that leaves this playlist by itself, watched or with its day, also leaves YouTube with both and out. Direct links stay here. Changes on YouTube cost 50 units each and are in GET /api/edits, where they can be undone. Ask with preview first.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/link`](api.md#post-apilistsnamelink) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `playlist` | string | yes | at most 200 characters | A YouTube playlist, by id or slug. Empty ends it, and both playlists stay as they are. |
| `preview` | boolean | no |  | Only answer what it would do. Changes nothing. |
| `way` | string | no | one of `both`, `in`, `out`; default `both` | both: what changes on either side is made on the other. in: what changes on YouTube is made here, and not the other way. out: what changes here is made on YouTube, and not the other way. |

## list_comments

Comments on all your videos, newest first, 50 a page, read from YouTube now. You have to have allowed comments when connecting.

|  |  |
|---|---|
| Route | [`GET /api/channel/comments`](api.md#get-apichannelcomments) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `held` | boolean | no |  | Only those held for you to look at. |
| `page` | string | no | at most 500 characters | The next of the previous page. |
| `q` | string | no | at most 200 characters | Only those with these words. |

## list_edits

What you asked to change on YouTube in the last 90 days, newest first: what is waiting, what was made, and what was refused.

|  |  |
|---|---|
| Route | [`GET /api/edits`](api.md#get-apiedits) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_history

What you watched on YouTube, newest first, a page at a time, from your Google Takeout file and from the browser extension, which reads your YouTube history page and sees what you play. A video is there once for each day you watched it, with the time of each playing that is known. Its watched field says how far you got, over all days.

|  |  |
|---|---|
| Route | [`GET /api/history`](api.md#get-apihistory) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `kind` | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `limit` | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no | at most 200 characters | Keep videos whose title or channel contains this, in any case. |
| `since` | string | no |  | Watched on or after this day, as 2026-12-31. |
| `until` | string | no |  | Watched on or before this day, as 2026-12-31. |

## list_history_videos

Each video in your watch history once, with how many times and on how many days you watched it, when first and last, and the time spent on it. Sorted by plays, most first, unless sort says otherwise. since and until count only the playings in those days.

|  |  |
|---|---|
| Route | [`GET /api/history/videos`](api.md#get-apihistoryvideos) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of ``, `asc`, `desc` | Default desc, and asc for title. |
| `kind` | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `limit` | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no | at most 200 characters | Keep videos whose title or channel contains this, in any case. |
| `since` | string | no |  | Count playings on or after this day, as 2026-12-31. |
| `sort` | string | no | one of `plays`, `last`, `first`, `days`, `watch_time`, `title`; default `plays` | plays (the default), last or first watched, days watched on, watch_time, or title. |
| `until` | string | no |  | Count playings on or before this day, as 2026-12-31. |

## list_liked

Videos you liked on YouTube, newest like first, 50 a page, read from YouTube now.

|  |  |
|---|---|
| Route | [`GET /api/youtube/liked`](api.md#get-apiyoutubeliked) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `page` | string | no | at most 500 characters | The next of the previous page. |

## list_managed

The playlists the app refreshes every day, the main one first, each with its rules, its next refresh and whether it waits for you.

|  |  |
|---|---|
| Route | [`GET /api/managed`](api.md#get-apimanaged) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## list_my_sessions

Where your account is signed in, a page at a time: id, when it started and was last seen, the browser, and the name you gave it. Through an API key no device is current. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/account/sessions`](api.md#get-apiaccountsessions) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_own_playlists

The playlists that live in this app, by name. They change nothing on YouTube, but for one that is kept in sync (link); those on YouTube are in GET /api/playlists (list_playlists over MCP).

|  |  |
|---|---|
| Route | [`GET /api/lists`](api.md#get-apilists) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_playlists

Your YouTube playlists, a page at a time, as of the last sync. YouTube keeps Watch Later and History out of its API, so they are not here; your history, from Google Takeout and the browser extension, is in GET /api/history (list_history over MCP).

|  |  |
|---|---|
| Route | [`GET /api/playlists`](api.md#get-apiplaylists) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_schedules

Schedules play several playlists one after the other, each for a time or from a time of day.

|  |  |
|---|---|
| Route | [`GET /api/schedules`](api.md#get-apischedules) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_skipped

Every video you skipped, newest first.

|  |  |
|---|---|
| Route | [`GET /api/skipped`](api.md#get-apiskipped) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_subscriptions

Every channel you subscribe to, a page at a time, with its newest upload and how many of its videos are in the library.

|  |  |
|---|---|
| Route | [`GET /api/subscriptions`](api.md#get-apisubscriptions) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dir` | string | no | one of `asc`, `desc` | Default asc. |
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no |  | Keep channels whose name contains this, in any case. |
| `sort` | string | no | one of `title`, `since`, `known`, `newest`, `plays`, `last_played`; default `title` | Field to sort the whole list by. Rows without it go last. |

## list_suggestions

Videos you could add to a managed playlist or one of your own, from your YouTube homepage and your subscriptions, ranked by what you watch, and what the last refreshes changed. Answer each with POST /api/suggestions/answer (answer_suggestion over MCP).

|  |  |
|---|---|
| Route | [`GET /api/suggestions`](api.md#get-apisuggestions) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## list_team

People with an active account, a page at a time: id and display name. Use the id wherever another tool asks for a user. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Route | [`GET /api/team`](api.md#get-apiteam) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_titles

The films and TV in your playlists by what the app found about their real titles: those to review, those shown under a real title, or those it found nothing for.

|  |  |
|---|---|
| Route | [`GET /api/titles`](api.md#get-apititles) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `show` | string | no | one of `review`, `changed`, `missing`; default `review` | review: found but not sure, for you to say. changed: shown under a real title, newest first. missing: nothing found. |

## list_trends

Leanings learned from the videos you added to your managed playlists and those you did not. They are trends, not rules: use them to inform a judgment, never to rule a video in or out. In the app they only move suggestions up or down a little, and they fade with time.

|  |  |
|---|---|
| Route | [`GET /api/suggestions/trends`](api.md#get-apisuggestionstrends) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## list_unfinished

Videos you began in this app's player and did not finish, the last played first, also those that left their playlist. Skipped ones are left out.

|  |  |
|---|---|
| Route | [`GET /api/unfinished`](api.md#get-apiunfinished) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

## list_uploads

The videos on your own channel, newest first, 50 a page, read from YouTube now.

|  |  |
|---|---|
| Route | [`GET /api/channel/uploads`](api.md#get-apichanneluploads) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `page` | string | no | at most 500 characters | The next of the previous page. |

## list_video_playlists

Every playlist of yours, on YouTube and in the app, with where the video is in it and the order the playlist is in. The video can be any on YouTube, a Short too.

|  |  |
|---|---|
| Route | [`GET /api/videos/{video_id}/playlists`](api.md#get-apivideosvideo_idplaylists) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  |  |

## list_videos

Videos from every channel you subscribe to, newest first, a page at a time. Search covers titles and descriptions.

|  |  |
|---|---|
| Route | [`GET /api/library/videos`](api.md#get-apilibraryvideos) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | no |  | Only this channel. |
| `dir` | string | no | one of `asc`, `desc`; default `desc` | Default desc. |
| `kind` | string | no | one of ``, `video`, `short`, `live`, `upcoming` | Only this kind. Empty is everything but Shorts. |
| `limit` | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `max_seconds` | integer | no | at least 0 | At most this long. 0 is any length. |
| `min_seconds` | integer | no | at least 0 | At least this long. 0 is any length. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | string | no | at most 200 characters | Words in the title or description. |
| `since` | string | no |  | Published on or after this date, as 2026-12-31. |
| `sort` | string | no | one of `published_at`, `duration`, `title`, `views`; default `published_at` |  |
| `until` | string | no |  | Published on or before this date, as 2026-12-31. |

## list_videos_censor

For many videos at once: whether each is censored for you, and whether it was listened to already. What is censored in one is in GET /api/censor/videos/{video_id} (get_video_censor over MCP).

|  |  |
|---|---|
| Route | [`GET /api/censor/videos`](api.md#get-apicensorvideos) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | string | no | at most 100 characters | The id or address of the playlist of yours that they are in. |
| `videos` | string | no |  | Up to 100 video ids, with commas between them. |

## make_own_playlist_mix

Takes out what the mix put in and chooses again, now. Videos you added, and those that stay, are left alone.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/mix/make`](api.md#post-apilistsnamemixmake) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## managed_log

Every refresh of a playlist in the last 90 days that changed something, newest first, with each video and why.

|  |  |
|---|---|
| Route | [`GET /api/playlists/{playlist_id}/managed/log`](api.md#get-apiplaylistsplaylist_idmanagedlog) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `limit` | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## mark_cut

For one place in one video, and for you alone. A word that is never bad to you goes in the allow of POST /api/censor/settings.

|  |  |
|---|---|
| Route | [`POST /api/censor/videos/{video_id}/mark`](api.md#post-apicensorvideosvideo_idmark) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | integer | yes | 0 to 1000000000 | The start of the cut. |
| `clean` | boolean | yes |  | true: it is no bad word, and is played. false: it is censored again. |
| `video_id` | string | yes |  | The id of a video on YouTube. |

## merge_playlists

Puts every video of some playlists in one, each once. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Route | [`POST /api/playlists/merge`](api.md#post-apiplaylistsmerge) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `delete` | boolean | no |  | Delete the others once every video has arrived. Needs a browser session. |
| `new_title` | string | no | at most 150 characters | Make a new playlist with this title instead of naming one. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `playlists` | array of string | yes |  | Ids or slugs of the playlists to take videos from. |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `privacy` | string | no | one of `public`, `unlisted`, `private`; default `private` | For a new playlist. |
| `to` | string | no | at most 200 characters | The id or slug of the playlist that gets them. |

## mint_api_key

Makes an agent key: acts as the same account as the calling key, an hour by default (expires_in_minutes, 1-1440, never past the calling key's expiry), with the calling key's role or a lower one. Use it to call this HTTP API directly, with Authorization: Bearer <credential>, for bulk work, large data or a route that has no MCP tool. It is revoked with the calling key, cannot make agent keys itself, and a key holds at most 5 live ones. Answers the key and its credential (shown only now), the server's base_url, the API reference's address and the address that revokes it.

|  |  |
|---|---|
| Route | [`POST /api/keys/self/mint`](api.md#post-apikeysselfmint) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_in_minutes` | integer or null | no | 1 to 1440 | 1-1440 (24 hours). Default 60. Never later than the calling key's own expiry. |
| `name` | string | no | at most 80 characters | A label for the key list. Default: Agent key. |
| `role` | string | no | one of `admin`, `user`, `viewer` | Default: the calling key's role. May be lower, never higher. |

## move_in_own_playlist

Moves items together, in the order they have.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/move`](api.md#post-apilistsnameitemsmove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `after` | string | no |  | The item they go after. Empty is the top. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## move_in_playlist

Moves entries, kept together in their order, to another place in the playlist. YouTube allows it only in a playlist whose order is set to manual there.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/videos/move`](api.md#post-apiplaylistsplaylist_idvideosmove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `after` | string | yes | at most 200 characters | The entry they go below. Empty is the top. |
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## my_storage

How many bytes your files use, and your quota (files.quota_bytes_per_user, always above 0).

|  |  |
|---|---|
| Route | [`GET /api/account/storage`](api.md#get-apiaccountstorage) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## pin_video

A pinned video never leaves the playlist, and new videos go below the pinned ones at the top. It does not move the video.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/managed/pin`](api.md#post-apiplaylistsplaylist_idmanagedpin) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | boolean | yes |  |  |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `video_id` | string | yes |  |  |

## preview_refresh

What a refresh would remove and add now, each with its reason, going by the last sync. Changes nothing.

|  |  |
|---|---|
| Route | [`GET /api/playlists/{playlist_id}/managed/preview`](api.md#get-apiplaylistsplaylist_idmanagedpreview) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## queue_playlists

Each plays to its end once the video that is on is over, and then the playlist or schedule goes on where it was.

|  |  |
|---|---|
| Route | [`POST /api/play/{name}/queue`](api.md#post-apiplaynamequeue) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `first` | boolean | no |  | Before the others that wait. |
| `lists` | array of string | yes |  | The playlists to queue, by id or address. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## rate_videos

Likes or dislikes videos on YouTube as you, or takes that back.

|  |  |
|---|---|
| Route | [`POST /api/youtube/rate`](api.md#post-apiyoutuberate) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `rating` | string | yes | one of `like`, `dislike`, `none` | none takes a like or dislike back. |
| `title` | string | no | at most 200 characters | The video's title, to show in your list of edits when the app does not know the video. |
| `videos` | array of string | yes |  |  |

## refresh_managed

Starts a refresh in the background instead of waiting for its time. It still keeps to the day's limits. What it changed is in GET /api/playlists/{playlist_id}/managed/log (managed_log over MCP).

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/managed/refresh`](api.md#post-apiplaylistsplaylist_idmanagedrefresh) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## refresh_title_models

Asks the service now, with your own key. It happens every day by itself, and costs nothing.

|  |  |
|---|---|
| Route | [`POST /api/title-settings/keys/{name}/models`](api.md#post-apititle-settingskeysnamemodels) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | one of `claude`, `openai`, `gemini`, `muse` |  |

## remove_from_own_playlist

They keep their history and places, and can be put back with restore.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/remove`](api.md#post-apilistsnameitemsremove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## remove_from_playlist

Takes entries out of a playlist on YouTube.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/videos/remove`](api.md#post-apiplaylistsplaylist_idvideosremove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

## rename_account

Change your own display name (1-80 characters). expect, when given, is the name you think it has now; if someone changed it meanwhile the rename is refused with the current name, so nothing is overwritten unseen.

|  |  |
|---|---|
| Route | [`POST /api/account/rename`](api.md#post-apiaccountrename) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes | 1 to 80 characters |  |
| `expect` | string or null | no |  |  |

## rename_own_playlist_item

Changes the title of a direct link in a playlist. A YouTube video keeps the title YouTube gives it.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/rename`](api.md#post-apilistsnameitemsrename) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `item` | string | yes |  |  |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `title` | string | yes | 1 to 300 characters |  |

## restore_to_own_playlist

Puts back what left the playlist, whether by hand or by itself, where it was. The last 300 are kept.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/restore`](api.md#post-apilistsnameitemsrestore) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## retry_media_tracker

For one that failed, that was not in the library, or that you had put back.

|  |  |
|---|---|
| Route | [`POST /api/media-tracker/{video_id}/retry`](api.md#post-apimedia-trackervideo_idretry) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## revoke_my_other_sessions

End every session your account has: through an API key there is no current device to keep, so every browser signs in again. API keys keep working. Answers with how many were removed.

|  |  |
|---|---|
| Route | [`POST /api/account/sessions/revoke-others`](api.md#post-apiaccountsessionsrevoke-others) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## revoke_my_session

End one of your signed-in sessions; that browser has to sign in again.

|  |  |
|---|---|
| Route | [`POST /api/account/sessions/{session_id}/revoke`](api.md#post-apiaccountsessionssession_idrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

## revoke_my_session_bulk

Runs revoke_my_session once per item: items holds each call's arguments, shared the arguments they have in common (an item's own win). In order; one failing does not stop the rest, and the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Route | [`POST /api/bulk/account/sessions/revoke`](api.md#post-apibulkaccountsessionsrevoke) |
| Read only | no |
| Destructive | yes |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

## say_video_taste

Teaches the mixes and the suggestions what you like, by one video. Nothing changes on YouTube.

|  |  |
|---|---|
| Route | [`POST /api/taste/{video}`](api.md#post-apitastevideo) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel` | string | no | at most 300 characters | The name of its channel. |
| `list` | string | no | at most 100 characters | The playlist it is said in: the id or address of one of your own, or the id of one on YouTube. It counts most there, half as much elsewhere for videos of the same kind, such as vlogs, and little for the rest. Empty: said outside a playlist. |
| `say` | string | yes | one of `more`, `less`, `` | more: more like this. less: not interested, and it is never chosen again, in any playlist. Empty takes back what was said last. |
| `title` | string | no | at most 300 characters |  |
| `video` | string | yes |  |  |

## say_videos_taste

The same as for one video, for many at once.

|  |  |
|---|---|
| Route | [`POST /api/taste`](api.md#post-apitaste) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `list` | string | no | at most 100 characters | The playlist it is said in: the id or address of one of your own, or the id of one on YouTube. It counts most there, half as much elsewhere for videos of the same kind, such as vlogs, and little for the rest. Empty: said outside a playlist. |
| `say` | string | yes | one of `more`, `less`, `` | more: more like this. less: not interested, and it is never chosen again, in any playlist. Empty takes back what was said last. |
| `videos` | array of string | yes |  |  |

## scan_video

Has the server listen to the video and write down every word with its time. It is done once for everyone here, and each person's own words are looked up in that. It comes before what is only looked for ahead of time. Asked again while it is under way, it goes on from the new place.

|  |  |
|---|---|
| Route | [`POST /api/censor/videos/{video_id}/scan`](api.md#post-apicensorvideosvideo_idscan) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `again` | boolean | no |  | Forget what was heard and listen to all of it again, for everyone here. |
| `at` | integer | no | 0 to 1000000000 | Where to begin, such as the place it plays at. The rest follows. |
| `video_id` | string | yes |  | The id of a video on YouTube. |

## search_youtube

Searches all of YouTube, 25 results a page. Everyone using the app shares 100 searches a day, and each page is one. For videos from your subscriptions use GET /api/library/videos (list_videos over MCP), which is free.

|  |  |
|---|---|
| Route | [`GET /api/youtube/search`](api.md#get-apiyoutubesearch) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `kind` | string | no | one of `video`, `channel`, `playlist`; default `video` |  |
| `length` | string | no | one of `any`, `short`, `medium`, `long`; default `any` | For videos: short is under 4 minutes, long over 20. |
| `order` | string | no | one of `relevance`, `date`, `viewCount`, `rating`; default `relevance` |  |
| `page` | string | no | at most 500 characters | The next of the previous page. |
| `q` | string | no | at most 200 characters | What to look for. |

## send_test_notification

Sends one to your own phone now, by each service that is set up.

|  |  |
|---|---|
| Route | [`POST /api/notices/test`](api.md#post-apinoticestest) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## send_to_playlist

Puts entries in another playlist, or a new one. Each leaves this one only once it is in the other, and none does with keep.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/videos/send`](api.md#post-apiplaylistsplaylist_idvideossend) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |
| `keep` | boolean | no |  | Copy them: they stay here too. |
| `new_title` | string | no | at most 150 characters | Make a new playlist with this title instead of naming one. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `to` | string | no | at most 200 characters | The other playlist's id or slug. |

## set_censor_settings

What is left out stays. A list or map that is given replaces the one before, so send all of it. Videos that were listened to follow at once.

|  |  |
|---|---|
| Route | [`POST /api/censor/settings`](api.md#post-apicensorsettings) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of object or null | no |  | Words of your own. |
| `add[].instead` | string | no | at most 60 characters | What the voice says. Empty: nothing. |
| `add[].words` | array of string | yes |  |  |
| `allow` | array of string or null | no |  | Names and sayings that are never censored. |
| `groups` | map of boolean or null | no |  | The groups to switch, by name. All others are as usual. |
| `instead` | map of string or null | no |  | What is said in place of a word, where that is not the usual. |
| `modal` | string or null | no | one of ``, `off` | off: your videos are never listened to on Modal. |
| `off` | array of string or null | no |  | Words that are not censored after all. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `voice` | string or null | no | one of ``, `woman`, `man` | Who says it. Empty: as usual. |

## set_channel_censor

For all its videos, for you. What is said about a video or a playlist comes first.

|  |  |
|---|---|
| Route | [`POST /api/censor/channels/{channel_id}`](api.md#post-apicensorchannelschannel_id) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `on` | string | yes | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |

## set_managed_rules

Changes the rules sent and leaves the others. What each one means is in GET /api/playlists/{playlist_id}/managed (get_managed over MCP). A changed time counts from the next day the playlist has not been refreshed.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/managed/rules`](api.md#post-apiplaylistsplaylist_idmanagedrules) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `adds` | integer or null | no |  |  |
| `at` | string or null | no |  |  |
| `channels` | array of string or null | no |  |  |
| `finished` | integer or null | no |  |  |
| `homepage` | boolean or null | no |  |  |
| `left_days` | integer or null | no |  |  |
| `longest` | integer or null | no |  |  |
| `main` | boolean | no |  | Make this the main playlist. The main one stays main until another is. |
| `per_channel` | integer or null | no |  |  |
| `picky` | boolean or null | no |  |  |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `removals` | boolean or null | no |  |  |
| `shortest` | integer or null | no |  |  |
| `subscriptions` | boolean or null | no |  |  |
| `timezone` | string or null | no |  |  |
| `words` | array of string or null | no |  |  |

## set_notifications

What is left out stays as it was.

|  |  |
|---|---|
| Route | [`POST /api/notices`](api.md#post-apinotices) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `finished` | boolean or null | no |  | Told when the last video ended. |
| `started` | boolean or null | no |  | Told once a playlist has played for 10 seconds. |
| `stopped` | boolean or null | no |  | Told when nothing has played on any device for the wait. A shorter pause is not told. |
| `wait` | integer or null | no | 1 to 120 | In minutes. |

## set_own_playlist_mix

Turns the mix of one of your own playlists on or off, or changes it. What is not sent stays. What you set stays as you set it; 0 or empty goes back to what is learned.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/mix`](api.md#post-apilistsnamemix) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `hour` | integer or null | no | 0 to 23 | The hour of the person's day at which the new videos go in. |
| `keepers` | integer or null | no | 0 to 10 | In a daily playlist: how many of the videos that stay come up between the new ones each day. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `on` | boolean | yes |  | Off: the app puts nothing in by itself. What is there stays. |
| `size` | integer or null | no | 0 to 50 | How many videos in a day, or how many it holds. 0: as learned. |
| `steps` | array of object or null | no |  |  |
| `steps[].channel` | string | no | at most 60 characters | The id of a channel to take first. Empty: as learned. |
| `steps[].count` | integer | no | 0 to 20 | How many of them. 0: as learned. |
| `steps[].kinds` | array of string | yes |  |  |
| `style` | string or null | no | one of `mixed`, `calm`, `spread`, `shows` | mixed: step by step, the kinds of a step in turns. calm: the longest last. spread: no channel twice in a row. shows: what was begun first, then episodes, then films. |

## set_own_playlist_stays

For single videos, whatever the playlist's kind.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/stays`](api.md#post-apilistsnameitemsstays) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `stays` | string | yes | one of ``, `keep`, `watched`, `today` | How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does. |

## set_own_playlist_timing

For single videos in a playlist: a time limit after which the next one plays, where to begin the first time, the part of it to play, and the hours of the day it plays in. What is not sent is cleared.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/items/timing`](api.md#post-apilistsnameitemstiming) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `end_at` | integer | no | 0 to 1000000 | Where it stops, in seconds, and the next one plays. Only the part from start_at to here plays, every time, and it counts as watched once that part was. 0: to its end. |
| `from_time` | string | no |  | A time of day such as 21:00, or empty. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `limit` | integer | no | 0 to 86400 | How many seconds it plays before the next video is on. It keeps its place, and goes on from there the next time. 0: to its end. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `start_at` | integer | no | 0 to 1000000 | Where it begins the first time it plays, in seconds. After that it goes on from where it was left, unless end_at is set. |
| `to_time` | string | no |  | A time of day such as 21:00, or empty. |

## set_player_settings

For everything you play, on all your devices. What is left out stays as it was. Captions that are off are kept off in every video, also where YouTube turns them on by itself. One playlist's own settings are changed with POST /api/lists/{name}/edit (edit_own_playlist over MCP).

|  |  |
|---|---|
| Route | [`POST /api/player`](api.md#post-apiplayer) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `buttons` | string or null | no | one of ``, `over`, `fold`, `always` | over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over. |
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `censor` | string or null | no | one of ``, `on`, `off` | Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off. |
| `design` | string or null | no | one of ``, `calm`, `bar`, `big` | How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `fullscreen` | string or null | no | one of ``, `on`, `off` | Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on. |
| `history` | string or null | no | one of ``, `on`, `off` | off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on. |
| `notices` | string or null | no | one of ``, `on`, `off` | Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on. |
| `together` | string or null | no | one of ``, `on`, `off` | Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on. |
| `volume` | string or null | no |  | How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first. |

## set_playlist_titles

Whether a playlist shows real titles for its films and TV, for every video, or not at all.

|  |  |
|---|---|
| Route | [`POST /api/title-settings/playlists/{playlist}`](api.md#post-apititle-settingsplaylistsplaylist) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mode` | string | yes | one of ``, `all`, `off` | Empty: films and TV. all: every video in it is looked up. off: YouTube's titles, but for one you typed. |
| `playlist` | string | yes | at most 100 characters | The id or address of one of your own playlists or of one on YouTube. |

## set_shortcuts

Replace your changed keyboard shortcuts: action name to binding, such as "search": "Mod+K" (Mod is Cmd on a Mac, Ctrl elsewhere). Send the whole set; an empty binding switches a key off, and {} puts every key back to its default. whoami shows the current set.

|  |  |
|---|---|
| Route | [`POST /api/account/shortcuts`](api.md#post-apiaccountshortcuts) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `shortcuts` | map of string | yes |  | Action name to binding, such as "search": "Mod+K". Mod is Cmd on a Mac and Ctrl elsewhere. Only changed shortcuts are listed; an empty binding switches that key off. Replaces the whole set; {} puts every key back to its default. |

## set_theme

Switch to another theme from your list (or the defaults), by its id.

|  |  |
|---|---|
| Route | [`POST /api/account/theme`](api.md#post-apiaccounttheme) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `theme_id` | string | yes |  | A theme's id. Empty for the first in the list. |

## set_themes

Replace your whole list of color themes (1 to 40) and pick the one you use. themes: null goes back to following the app's defaults. A theme is the Theme schema in the API reference (config/api.json): id, name, mode light|dark, accent, second, and optional colors as #rrggbb. whoami shows the current list.

|  |  |
|---|---|
| Route | [`POST /api/account/themes`](api.md#post-apiaccountthemes) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `theme_id` | string | no |  | The theme you use. |
| `themes` | array of object or null | no |  | Your whole list, 1 to 40 themes. null goes back to following the app's defaults. |
| `themes[].accent` | string | yes |  | The main color: what you can press. |
| `themes[].background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].button` | object or null | no |  | How the theme's buttons look. A choice left out is the default (rounded, normal, raised, normal). |
| `themes[].button.case` | string | no | one of `normal`, `upper` |  |
| `themes[].button.depth` | string | no | one of `flat`, `raised`, `glossy` |  |
| `themes[].button.shape` | string | no | one of `square`, `soft`, `rounded`, `pill` |  |
| `themes[].button.weight` | string | no | one of `normal`, `medium`, `bold` |  |
| `themes[].dark` | object or null | no |  | A light theme's colors for dark mode, kept while it is light. Switching the theme to dark swaps them in. A light theme's light (or a dark theme's dark) is dropped. |
| `themes[].dark.accent` | string | yes |  | The main color: what you can press. |
| `themes[].dark.background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].dark.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].dark.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].dark.surface` | string | no |  | Cards. Left out: the mode's own. |
| `themes[].id` | string | yes |  | Lower-case letters, digits, - and _, up to 32. |
| `themes[].light` | object or null | no |  | A dark theme's colors for light mode, kept while it is dark. Switching the theme to light swaps them in. |
| `themes[].light.accent` | string | yes |  | The main color: what you can press. |
| `themes[].light.background` | string | no |  | The page. Left out: the mode's own. |
| `themes[].light.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].light.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].light.surface` | string | no |  | Cards. Left out: the mode's own. |
| `themes[].mode` | string | yes | one of `light`, `dark` |  |
| `themes[].name` | string | yes |  | 1 to 60 characters. |
| `themes[].overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `themes[].second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `themes[].surface` | string | no |  | Cards. Left out: the mode's own. |

## set_title

Only for you, and nothing changes on YouTube. A typed title is looked up, so that it gets its official name, year and links; when no database has it, it stays as you typed it. The app never overwrites it.

|  |  |
|---|---|
| Route | [`POST /api/titles/{video_id}`](api.md#post-apititlesvideo_id) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `exact` | boolean | no |  | Keep the title just as it is typed, without looking it up. |
| `title` | string | no | at most 200 characters | For typed: the title, with the year or S1 E2 if you know it, or an IMDb link. |
| `use` | string | yes | one of `typed`, `found`, `youtube`, `app` | typed: the title sent. found: what the app found, though it was not sure. youtube: YouTube's title. app: leave it to the app again. |
| `video_id` | string | yes |  | The video's id. |

## set_title_settings

What is left out stays. A setting you never set, or name in inherit, is the owner's. Your words are read with the owner's, when the AI looks up a video you have.

|  |  |
|---|---|
| Route | [`POST /api/title-settings`](api.md#post-apititle-settings) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai_when` | string or null | no | one of `all`, `finished`, `off` |  |
| `format` | string or null | no | one of `year`, `plain` |  |
| `inherit` | array of string | no |  | Settings to take from the owner again. |
| `instructions` | string or null | no | at most 4000 characters | Your own words for the AI. |
| `per_day` | integer or null | no | 0 to 5000 | The most AI lookups in a day. |
| `service` | string or null | no | one of ``, `claude`, `openai`, `gemini`, `muse` |  |
| `steps` | integer or null | no | 2 to 20 | The most times the AI is asked for one video. |

## set_video_censor

For you, on all your devices. What is left out stays as it was. With on set to on it is also listened to, if nobody asked for that before.

|  |  |
|---|---|
| Route | [`POST /api/censor/videos/{video_id}`](api.md#post-apicensorvideosvideo_id) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `video_id` | string | yes |  | The id of a video on YouTube. |

## set_video_kind

Corrects what the mixes take a video, or its whole channel, for. It holds until you change it.

|  |  |
|---|---|
| Route | [`POST /api/kinds`](api.md#post-apikinds) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `kind` | string | yes | one of ``, `music`, `vlog`, `podcast`, `asmr`, `tv`, `movie`, `learning`, `other` | Empty takes back what you said. |
| `video` | string | yes |  |  |
| `whole_channel` | boolean | no |  | Say it of all videos of its channel, instead of this one. |

## set_video_volume

Kept for this video, on all your devices. It lowers the video below the device's own volume, which no web page can change. An iPhone does not let a page change a YouTube video's volume, so there the player says to turn it down. What is left out stays as it was.

|  |  |
|---|---|
| Route | [`POST /api/volumes/{video_id}`](api.md#post-apivolumesvideo_id) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `video_id` | string | yes |  | The video's id. |
| `volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |

## set_videos_censor

Like POST /api/censor/videos/{video_id} (set_video_censor over MCP), for up to 5,000 at once: all of them change, or none.

|  |  |
|---|---|
| Route | [`POST /api/censor/videos`](api.md#post-apicensorvideos) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `each` | array of object | no |  | Videos that each get their own, such as the before of an earlier call to undo it. |
| `each[].on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `each[].sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `each[].video_id` | string | yes |  |  |
| `on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `videos` | array of string | no |  | The videos that all get what is given here. |

## set_videos_sound

Like POST /api/volumes/{video_id} (set_video_volume over MCP), for up to 5,000 videos at once: all of them change, or none. What is left out stays as it was.

|  |  |
|---|---|
| Route | [`POST /api/volumes`](api.md#post-apivolumes) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `each` | array of object | no |  | Videos that each get their own, such as the before of an earlier call to undo it. |
| `each[].captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `each[].effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `each[].video_id` | string | yes |  |  |
| `each[].volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `videos` | array of string | no |  | The videos that all get the volume, effect and captions given here. |
| `volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |

## skip_video

Collects it with the skipped videos (GET /api/skipped, list_skipped over MCP). It leaves a daily or watch playlist, and stays in one that keeps its videos.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/skip`](api.md#post-apilistsnameskip) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | number | no | 0 to 1000000 | How far in it was, in seconds. |
| `item` | string | yes |  |  |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `why` | string | no | one of ``, `not_now`, `mood`, `seen`, `long`, `dull`, `never` | not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again. |

## sort_playlist

Puts a playlist's videos in order on YouTube, with as few moves as it takes. Pinned ones at the top stay there. YouTube allows it only in a playlist whose order is set to manual there. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/sort`](api.md#post-apiplaylistsplaylist_idsort) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `by` | string | yes | one of `title`, `channel`, `published`, `added`, `duration`, `views`, `watched`, `random`, `reverse` | random is a shuffle, reverse turns the order it has now around; neither uses dir. |
| `dir` | string | no | one of `asc`, `desc`; default `asc` |  |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `seed` | integer | no | 0 to 2147483647 | Any number, for random: the same one gives the same order, so send the preview's again. |

## split_playlist

Divides a playlist's videos over new ones, which get its title with a number or the channel's name, and its privacy. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/split`](api.md#post-apiplaylistsplaylist_idsplit) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `by` | string | yes | one of `size`, `channel` | size: parts of size videos, in order. channel: one for each channel with at least size videos. |
| `keep` | boolean | no | default `true` | Copy the videos: the playlist stays whole. Otherwise they move, and by size the first part stays where it is. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `size` | integer | yes | 1 to 5000 |  |

## stop_edit

Leaves out what an edit has not done yet. What it did stays, and can be undone.

|  |  |
|---|---|
| Route | [`POST /api/edits/{edit_id}/stop`](api.md#post-apieditsedit_idstop) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit_id` | string | yes |  |  |

## subscribe

Subscribes you to channels on YouTube. Their videos come into the library with the next sync.

|  |  |
|---|---|
| Route | [`POST /api/subscriptions/add`](api.md#post-apisubscriptionsadd) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_ids` | array of string | yes |  |  |

## sync_own_playlist

Reads its YouTube playlist again and carries over what changed, without waiting for the hourly sync. One that paused goes on.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/sync`](api.md#post-apilistsnamesync) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `anyway` | boolean | no |  | Also when many videos would be removed. |
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## test_media_tracker

Reads one title from its library. Nothing is changed there.

|  |  |
|---|---|
| Route | [`POST /api/media-tracker/test`](api.md#post-apimedia-trackertest) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## test_title_key

Makes one small request with it. An AI service is asked one short question, with the model and settings that are set.

|  |  |
|---|---|
| Route | [`POST /api/title-settings/keys/{name}/test`](api.md#post-apititle-settingskeysnametest) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` |  |

## tidy_playlist

Takes out the kinds of videos you name. Pinned ones stay. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/tidy`](api.md#post-apiplaylistsplaylist_idtidy) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | no | 1 to 10000; default `365` | What counts as old. |
| `percent` | integer | no | 10 to 100; default `90` | What counts as watched. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `what` | array of string | yes |  | duplicates: second copies. gone: deleted or private videos. watched: seen at least percent. shorts: Shorts. old: added more than days ago. |

## undelete_own_playlist

By its id, within 30 days.

|  |  |
|---|---|
| Route | [`POST /api/lists/{name}/undelete`](api.md#post-apilistsnameundelete) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## undelete_schedule

By its id, within 30 days.

|  |  |
|---|---|
| Route | [`POST /api/schedules/{name}/undelete`](api.md#post-apischedulesnameundelete) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

## undo_edit

Puts back what an edit changed, as an edit of its own. A deleted playlist comes back as a new one with the same videos and another address. Undoing the making of a playlist deletes it, which needs a browser session.

|  |  |
|---|---|
| Route | [`POST /api/edits/{edit_id}/undo`](api.md#post-apieditsedit_idundo) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit_id` | string | yes |  |  |

## undo_media_tracker

Makes it there what it was before you finished it here.

|  |  |
|---|---|
| Route | [`POST /api/media-tracker/{video_id}/undo`](api.md#post-apimedia-trackervideo_idundo) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `video_id` | string | yes |  | The video's id. |

## undo_refresh

Puts back what a refresh removed, in its old place, and takes out what it added, in the background. A video taken out this way is not added again by itself.

|  |  |
|---|---|
| Route | [`POST /api/playlists/{playlist_id}/managed/undo`](api.md#post-apiplaylistsplaylist_idmanagedundo) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist_id` | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `run_id` | string | yes |  | From the log. |

## undo_skip

The video is no longer counted as skipped, and goes back where it was.

|  |  |
|---|---|
| Route | [`POST /api/skipped/{video_id}/undo`](api.md#post-apiskippedvideo_idundo) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `put_back` | boolean | no | default `true` | Also put it back in the playlist it left. |
| `video_id` | string | yes |  |  |

## unqueue_playlists

They stay as they are; they only no longer wait.

|  |  |
|---|---|
| Route | [`POST /api/play/{name}/queue/remove`](api.md#post-apiplaynamequeueremove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `waiting` | array of string | yes |  | The ids they have in the queue. |

## unsubscribe

Ends subscriptions on YouTube. Undoing it subscribes again, from that day.

|  |  |
|---|---|
| Route | [`POST /api/subscriptions/remove`](api.md#post-apisubscriptionsremove) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_ids` | array of string | yes |  |  |

## watch_time

How many videos you have watched some of and for how long, since the browser extension was connected. Each video's own progress is in list_videos and get_playlist.

|  |  |
|---|---|
| Route | [`GET /api/watched`](api.md#get-apiwatched) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## whoami

The account this API key belongs to, the role it acts with (role -- never higher than the key's own scope), and the account's own role.

|  |  |
|---|---|
| Route | [`GET /api/me`](api.md#get-apime) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## youtube_allowance

How many YouTube units you and the whole app have used today, and when the count starts again.

|  |  |
|---|---|
| Route | [`GET /api/youtube/allowance`](api.md#get-apiyoutubeallowance) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## youtube_status

Which YouTube channel is connected, when it was last synced, and how much is in the library.

|  |  |
|---|---|
| Route | [`GET /api/youtube`](api.md#get-apiyoutube) |
| Read only | yes |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## youtube_sync

Read your subscriptions, playlists and new uploads from YouTube now. It happens every hour by itself.

|  |  |
|---|---|
| Route | [`POST /api/youtube/sync`](api.md#post-apiyoutubesync) |
| Read only | no |
| Destructive | no |

**Arguments**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|

## HTTP only

Routes an API key may call that have no tool, and why.

| Route | Why |
|---|---|
| [`GET /api/account/export`](api.md#get-apiaccountexport) | the export is a binary stream |
| [`GET /api/admin/users/{user_id}/keys`](api.md#get-apiadminusersuser_idkeys) | Manages API keys, which no MCP tool does. |
| [`GET /api/api.json`](api.md#get-apiapijson) | The API reference itself; GET /api/mcp.json is the MCP one. |
| [`GET /api/api.md`](api.md#get-apiapimd) | The API reference itself, for people; GET /api/api.json is the same as JSON. |
| [`GET /api/censor/voice`](api.md#get-apicensorvoice) | It is a sound, for the player. |
| [`GET /api/extension.zip`](api.md#get-apiextensionzip) | A browser extension, for a person to install. |
| [`GET /api/lists/{name}/together`](api.md#get-apilistsnametogether) | The player holds this open to stay in step with your other devices. |
| [`GET /api/mcp.json`](api.md#get-apimcpjson) | The MCP reference itself; tools/list gives the same list. |
| [`GET /api/mcp.md`](api.md#get-apimcpmd) | The MCP reference itself, for people; tools/list gives the same list. |
| [`GET /api/owner/instances`](api.md#get-apiownerinstances) | For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| [`GET /metrics`](api.md#get-metrics) | Scraped by Prometheus over HTTP. |
| [`POST /api/account/import`](api.md#post-apiaccountimport) | the import is a binary stream |
| [`POST /api/admin/keys/{key_id}/revoke`](api.md#post-apiadminkeyskey_idrevoke) | Manages API keys, which no MCP tool does. |
| [`POST /api/admin/users/{user_id}/export`](api.md#post-apiadminusersuser_idexport) | a transfer bundle is a binary stream |
| [`POST /api/admin/users/{user_id}/import`](api.md#post-apiadminusersuser_idimport) | a transfer bundle is a binary stream |
| [`POST /api/admin/users/{user_id}/keys`](api.md#post-apiadminusersuser_idkeys) | Makes an API key, which no MCP tool does. |
| [`POST /api/censor/settings/modal`](api.md#post-apicensorsettingsmodal) | Keys are entered in the app, by the person they belong to. |
| [`POST /api/files/{file_id}/chunks/{index}`](api.md#post-apifilesfile_idchunksindex) | File bytes: MCP messages are JSON, and clients cap their size. files_start_upload says where to send each piece, with the same key. |
| [`POST /api/keys/self/revoke`](api.md#post-apikeysselfrevoke) | Revokes the calling key: over MCP it would end the connection's own key. |
| [`POST /api/keys/self/rotate`](api.md#post-apikeysselfrotate) | Makes an API key's credential, which no MCP tool does. |
| [`POST /api/lists/{name}/open`](api.md#post-apilistsnameopen) | The player calls this when an address is opened. |
| [`POST /api/lists/{name}/playing`](api.md#post-apilistsnameplaying) | The player calls this as it goes from one video to the next. |
| [`POST /api/lists/{name}/together`](api.md#post-apilistsnametogether) | Sent by the player when you play, pause, jump or change the video. |
| [`POST /api/lists/{name}/together/leave`](api.md#post-apilistsnametogetherleave) | Sent by the player when it is closed. |
| [`POST /api/logout`](api.md#post-apilogout) | Ends a browser session; a key has none to end. |
| [`POST /api/logs/events`](api.md#post-apilogsevents) | The browser's own activity reports (track.js), not an action. |
| [`POST /api/media-tracker`](api.md#post-apimedia-tracker) | Keys are entered in the app, by the person they belong to. |
| [`POST /api/notices/keys/{service}`](api.md#post-apinoticeskeysservice) | Keys are entered in the app, by the person they belong to. |
| [`POST /api/owner/instances`](api.md#post-apiownerinstances) | For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| [`POST /api/owner/instances/{iid}/admins`](api.md#post-apiownerinstancesiidadmins) | For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| [`POST /api/owner/instances/{iid}/rename`](api.md#post-apiownerinstancesiidrename) | For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| [`POST /api/owner/instances/{iid}/users/{user_id}/move`](api.md#post-apiownerinstancesiidusersuser_idmove) | For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| [`POST /api/places`](api.md#post-apiplaces) | Sent by the app's player while it plays. |
| [`POST /api/play/{name}/on`](api.md#post-apiplaynameon) | The player calls this when a part is over. |
| [`POST /api/play/{name}/played`](api.md#post-apiplaynameplayed) | The player calls this while it plays. |
| [`POST /api/portal/owner-login-link`](api.md#post-apiportalowner-login-link) | ProjectPortal's own call: a way in as the owner is never an agent's tool. |
| [`POST /api/suggestions/homepage`](api.md#post-apisuggestionshomepage) | Sent by the browser extension, from a page only it can read. |
| [`POST /api/timezone`](api.md#post-apitimezone) | The web app sends the browser's own time zone. |
| [`POST /api/title-settings/keys/{name}`](api.md#post-apititle-settingskeysname) | Keys are entered in the app, by the person they belong to. |
| [`POST /api/watched`](api.md#post-apiwatched) | Sent by the browser extension while a video plays. |
| [`POST /api/watched/history`](api.md#post-apiwatchedhistory) | Sent by the browser extension, from a page only it can read. |
| [`POST /api/watched/takeout`](api.md#post-apiwatchedtakeout) | A whole watch history, read from a file by the History screen. |
| [`POST /mcp`](api.md#post-mcp) | The MCP endpoint itself. |
