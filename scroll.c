#include <ibus.h>
#include <rime_api.h>
#include <string.h>

#define ROWS 4
#define COLS 6
#define CAPACITY (ROWS * COLS)
static RimeApi *api;
typedef struct {
    IBusEngine parent;
    RimeSessionId sid;
    int start, count, selected;
    guint pending_shift, hint_timer;
    size_t tail;  // Bytes to the right of the panel caret in Rime's input.
    gboolean more, sensitive, expanded;
} Scroll;
typedef IBusEngineClass ScrollClass;
G_DEFINE_TYPE(Scroll, scroll, IBUS_TYPE_ENGINE)

static int grid_rows(Scroll *s) {
    return (s->count + COLS - 1) / COLS;
}
// Only consume a commit after a Rime operation, never on a panel redraw.
static gboolean commit_pending(Scroll *s) {
    RIME_STRUCT(RimeCommit, commit);
    if (!api->get_commit(s->sid, &commit)) return FALSE;
    s->tail = 0;
    IBusText *text = ibus_text_new_from_string(commit.text);
    api->free_commit(&commit);
    ibus_engine_commit_text(IBUS_ENGINE(s), text);
    return TRUE;
}
static gboolean show_pinyin(Scroll *s, const char *hint) {
    IBusEngine *e = IBUS_ENGINE(s);
    RIME_STRUCT(RimeContext, ctx);
    gboolean valid = api->get_context(s->sid, &ctx);
    gboolean has_menu = valid && ctx.menu.num_candidates > 0;
    const char *raw = api->get_input(s->sid);
    if (!raw || !*raw) s->tail = 0;
    // Display the literal spelling while editing, without Rime's separator spaces.
    GString *display = g_string_new(s->tail ? raw : valid ? ctx.composition.preedit : NULL);
    if (valid) api->free_context(&ctx);
    if (display->len && !s->expanded) {
        // A left-aligned stroke hugs the last letter. Center it between letters.
        if (s->tail)
            g_string_insert(display, display->len - MIN(s->tail, display->len), "|");
        else
            g_string_append(display, "⎸");
    }
    if (hint) {
        if (display->len) g_string_append(display, "  ");
        g_string_append(display, hint);
    }
    if (display->len)
        ibus_engine_update_auxiliary_text(e, ibus_text_new_from_string(display->str), TRUE);
    else
        ibus_engine_hide_auxiliary_text(e);
    g_string_free(display, TRUE);
    return has_menu;
}
static void render(Scroll *s) {
    IBusEngine *e = IBUS_ENGINE(s);
    s->count = 0;
    s->more = FALSE;
    // Keep composition in the panel. Only final text enters the client.
    if (!show_pinyin(s, NULL)) {
        ibus_engine_hide_lookup_table(e);
        return;
    }
    int limit = s->expanded ? CAPACITY : COLS;
    char *words[CAPACITY] = {0};
    int widths[COLS] = {0};
    RimeCandidateListIterator it = {0};
    if (api->candidate_list_from_index(s->sid, &it, s->start)) {
        while (api->candidate_list_next(&it)) {
            if (s->count == limit) { s->more = TRUE; break; }
            int i = s->count++;
            words[i] = g_strdup(it.candidate.text);
            int col = i % COLS;
            int width = g_utf8_strlen(words[i], -1);
            widths[col] = MAX(widths[col], width);
        }
        api->candidate_list_end(&it);
    }
    s->selected = CLAMP(s->selected, 0, MAX(0, s->count - 1));
    int cursor = !s->expanded ? s->selected : s->selected / COLS;
    IBusLookupTable *table = ibus_lookup_table_new(s->expanded ? ROWS : COLS, 0, TRUE, FALSE);
    ibus_lookup_table_set_orientation(table, s->expanded ? IBUS_ORIENTATION_VERTICAL : IBUS_ORIENTATION_HORIZONTAL);
    if (s->expanded) {
        int rows = grid_rows(s);
        for (int row = 0; row < rows; row++) {
            GString *line = g_string_new(NULL);
            for (int col = 0; col < COLS; col++) {
                int i = row * COLS + col;
                if (i >= s->count) break;
                gboolean active = i == s->selected;
                g_string_append_printf(line, "%d%s%s%s", i % COLS + 1, active ? "【" : "　", words[i], active ? "】" : "　");
                if (col < COLS - 1)
                    for (int n = g_utf8_strlen(words[i], -1); n < widths[col]; n++) g_string_append(line, "　");
            }
            ibus_lookup_table_set_label(table, row, ibus_text_new_from_string(" "));
            ibus_lookup_table_append_candidate(table, ibus_text_new_from_string(line->str));
            g_string_free(line, TRUE);
        }
    } else {
        for (int i = 0; i < s->count; i++)
            ibus_lookup_table_append_candidate(table, ibus_text_new_from_string(words[i]));
    }
    for (int i = 0; i < s->count; i++) g_free(words[i]);
    if (s->count) ibus_lookup_table_set_cursor_pos(table, cursor);
    ibus_engine_update_lookup_table(e, table, s->count > 0);
}
static void refresh(Scroll *s) {
    s->expanded = FALSE;
    s->start = s->selected = 0;
    render(s);
}
static void arrow(Scroll *s, int step) {
    if (!s->expanded && ABS(step) == COLS) {
        s->expanded = TRUE;
    } else if (ABS(step) == 1) {
        int col = s->selected % COLS + step;
        if (col < 0 || col >= COLS || s->selected + step >= s->count) return;
        s->selected += step;
    } else {
        int pos = s->selected + step;
        if (pos < 0 && s->start >= COLS) s->start -= COLS;
        else if (pos >= s->count && s->more) s->start += COLS;
        else if (pos >= 0 && pos < s->count) s->selected = pos;
        else return;
    }
    render(s);
}
static void shift_rows(Scroll *s, int direction, gboolean page) {
    if (!s->count) return;
    int step = page && s->expanded ? CAPACITY : COLS;
    if (direction < 0) s->start = MAX(0, s->start - step);
    else if (s->more) s->start += step;
    render(s);
}
static void up(IBusEngine *e) { shift_rows((Scroll *)e, -1, FALSE); }
static void down(IBusEngine *e) { shift_rows((Scroll *)e, 1, FALSE); }
static void prev(IBusEngine *e) { shift_rows((Scroll *)e, -1, TRUE); }
static void next(IBusEngine *e) { shift_rows((Scroll *)e, 1, TRUE); }
static void choose(Scroll *s, guint index) {
    if (index < (guint)s->count && api->select_candidate(s->sid, s->start + index)) {
        s->tail = 0;
        commit_pending(s);
        refresh(s);
    }
}
static void click(IBusEngine *e, guint row, guint button, guint state) {
    Scroll *s = (Scroll *)e;
    if (button != 1) return;
    if (!s->expanded) choose(s, row);
    else if (row < (guint)grid_rows(s)) {
        s->start += row * COLS;
        s->selected = 0;
        s->expanded = FALSE;
        render(s);
    }
}
static gboolean hide_mode_hint(gpointer data) {
    Scroll *s = data;
    s->hint_timer = 0;
    show_pinyin(s, NULL);
    return G_SOURCE_REMOVE;
}
static void toggle_option(Scroll *s, const char *option, const char *on, const char *off) {
    gboolean enabled = !api->get_option(s->sid, option);
    api->set_option(s->sid, option, enabled);
    show_pinyin(s, enabled ? on : off);
    s->hint_timer = g_timeout_add(700, hide_mode_hint, s);
}
static void reset(IBusEngine *e) {
    Scroll *s = (Scroll *)e;
    g_clear_handle_id(&s->hint_timer, g_source_remove);
    s->pending_shift = 0;
    s->tail = 0;
    api->clear_composition(s->sid);
    refresh(s);
}
static void commit_raw(IBusEngine *e, const char *raw) {
    // Copy the spelling before clearing Rime's input buffer.
    IBusText *text = ibus_text_new_from_string(raw);
    reset(e);
    ibus_engine_commit_text(e, text);
}
static void content(IBusEngine *e, guint purpose, guint hints) {
    Scroll *s = (Scroll *)e;
    s->sensitive = purpose == IBUS_INPUT_PURPOSE_PASSWORD || purpose == IBUS_INPUT_PURPOSE_PIN;
    if (s->sensitive) reset(e);
}
// Keep Rime at the end between edits so candidates cover the entire spelling.
static void edit_input(Scroll *s, guint k, size_t pos) {
    if (k == IBUS_KEY_BackSpace && !pos) return;
    if (s->tail) api->set_caret_pos(s->sid, pos);
    api->process_key(s->sid, k, 0);
    const char *input = api->get_input(s->sid);
    size_t len = input ? strlen(input) : 0;
    size_t caret = api->get_caret_pos(s->sid);
    s->tail = len - MIN(caret, len);
    if (s->tail) api->set_caret_pos(s->sid, len);
    commit_pending(s);
    refresh(s);
}
static gboolean key(IBusEngine *e, guint k, guint code, guint mods) {
    Scroll *s = (Scroll *)e;
    gboolean release = (mods & IBUS_RELEASE_MASK) != 0;
    guint shortcuts = IBUS_CONTROL_MASK | IBUS_MOD1_MASK | IBUS_SUPER_MASK |
                      IBUS_MOD4_MASK | IBUS_META_MASK | IBUS_HYPER_MASK;
    if (!release) {
        if (s->pending_shift != k) s->pending_shift = 0;
        if (s->hint_timer) {
            g_clear_handle_id(&s->hint_timer, g_source_remove);
            show_pinyin(s, NULL);
        }
    }
    if (k == IBUS_KEY_Tab || k == IBUS_KEY_ISO_Left_Tab || k == IBUS_KEY_KP_Tab) return FALSE;
    if (s->sensitive || (mods & (IBUS_SUPER_MASK | IBUS_MOD4_MASK))) return FALSE;
    const char *raw = api->get_input(s->sid);
    // Use the system lock state even if Caps Lock was pressed in another window.
    // Leave both Rime options intact so unlocking restores the previous mode.
    if (k == IBUS_KEY_Caps_Lock || (mods & IBUS_LOCK_MASK)) {
        s->pending_shift = 0;
        if (!release && raw && *raw) commit_raw(e, raw);
        return FALSE;
    }
    // Resolve Shift only on release. Any intervening key cancels the tap.
    if (k == IBUS_KEY_Shift_L || k == IBUS_KEY_Shift_R) {
        if (!release) {
            if (!(mods & (shortcuts | IBUS_SHIFT_MASK))) s->pending_shift = k;
            return s->pending_shift == k;
        }
        gboolean tap = s->pending_shift == k && !(mods & shortcuts);
        s->pending_shift = 0;
        if (!tap) return FALSE;
        if (raw && *raw) commit_raw(e, raw);
        else toggle_option(s, "ascii_mode", "英文", "中文");
        return TRUE;
    }
    if (api->get_option(s->sid, "ascii_mode")) return FALSE;
    // XKB can map physical F13 to XF86Tools. Distinguish it from the Tools key.
    if (k == IBUS_KEY_F13 || (k == IBUS_KEY_Tools && (code == 183 || code == 191))) {
        if (mods & (shortcuts | IBUS_SHIFT_MASK | IBUS_MOD5_MASK)) return FALSE;
        if (!release) toggle_option(s, "ascii_punct", "英文标点", "中文标点");
        return TRUE;
    }
    if (k == IBUS_KEY_Return || k == IBUS_KEY_KP_Enter) {
        if (release || !raw || !*raw || (mods & (shortcuts | IBUS_SHIFT_MASK)))
            return FALSE;
        commit_raw(e, raw);
        return TRUE;
    }
    if (raw && *raw && !(mods & shortcuts)) {
        if (!(mods & IBUS_SHIFT_MASK)) {
            size_t len = strlen(raw);
            size_t pos = len - MIN(s->tail, len);
            if (!s->expanded && (k == IBUS_KEY_Left || k == IBUS_KEY_Right)) {
                if (release) return TRUE;
                const char *at = raw + pos;
                if (k == IBUS_KEY_Left && pos) at = g_utf8_prev_char(at);
                if (k == IBUS_KEY_Right && pos < len) at = g_utf8_next_char(at);
                s->tail = len - (at - raw);
                render(s);
                return TRUE;
            }
            if (k == IBUS_KEY_BackSpace || k == IBUS_KEY_Delete || k == IBUS_KEY_KP_Delete) {
                guint edit = k == IBUS_KEY_BackSpace || pos == len ? IBUS_KEY_BackSpace : IBUS_KEY_Delete;
                if (!release) edit_input(s, edit, pos);
                return TRUE;
            }
            if (s->tail && ((k >= 'a' && k <= 'z') || k == '\'')) {
                if (!release) edit_input(s, k, pos);
                return TRUE;
            }
        }
    }
    if (s->count && !(mods & (IBUS_RELEASE_MASK | IBUS_CONTROL_MASK | IBUS_MOD1_MASK | IBUS_SHIFT_MASK))) {
        if (k >= '1' && k <= '9') {
            int col = k - '1';
            if (col < COLS) choose(s, s->selected / COLS * COLS + col);
            return TRUE;
        }
        switch (k) {
        case IBUS_KEY_space: choose(s, s->selected); return TRUE;
        case IBUS_KEY_Up: arrow(s, -COLS); return TRUE;
        case IBUS_KEY_Down: arrow(s, COLS); return TRUE;
        case IBUS_KEY_Left: arrow(s, -1); return TRUE;
        case IBUS_KEY_Right: arrow(s, 1); return TRUE;
        case IBUS_KEY_Escape:
            if (!s->expanded) break;
            refresh(s); return TRUE;
        case IBUS_KEY_Page_Up: case '-': prev(e); return TRUE;
        case IBUS_KEY_Page_Down: case '=': next(e); return TRUE;
        }
    }
    gboolean handled = api->process_key(s->sid, k, mods);
    gboolean committed = commit_pending(s);
    if (handled || committed) refresh(s);
    return handled || committed;
}
static void scroll_init(Scroll *s) {
    s->sid = api->create_session();
    api->select_schema(s->sid, "rime_ice");
    api->set_option(s->sid, "ascii_mode", FALSE);
}
static void destroy(IBusObject *o) {
    Scroll *s = (Scroll *)o;
    g_clear_handle_id(&s->hint_timer, g_source_remove);
    if (s->sid) api->destroy_session(s->sid);
    s->sid = 0;
    IBUS_OBJECT_CLASS(scroll_parent_class)->destroy(o);
}
static void scroll_class_init(ScrollClass *klass) {
    IBUS_OBJECT_CLASS(klass)->destroy = destroy;
    klass->process_key_event = key;
    klass->candidate_clicked = click;
    klass->cursor_up = up;
    klass->cursor_down = down;
    klass->page_up = prev;
    klass->page_down = next;
    klass->reset = reset;
    klass->focus_out = reset;
    klass->set_content_type = content;
}
int main(void) {
    ibus_init();
    api = rime_get_api();
    RIME_STRUCT(RimeTraits, traits);
    traits.shared_data_dir = "/usr/share/rime-data";
    traits.user_data_dir = g_build_filename(g_get_user_data_dir(), "scroll-pinyin", "data", NULL);
    traits.staging_dir = g_build_filename(g_get_user_config_dir(), "ibus", "rime", "build", NULL);
    traits.app_name = "rime.scroll";
    traits.min_log_level = 2;
    traits.log_dir = "";
    if (g_mkdir_with_parents(traits.user_data_dir, 0700)) return 1;
    api->setup(&traits);
    api->initialize(&traits);
    IBusBus *bus = ibus_bus_new();
    if (!ibus_bus_is_connected(bus)) return 2;
    g_signal_connect(bus, "disconnected", G_CALLBACK(ibus_quit), NULL);
    IBusFactory *factory = ibus_factory_new(ibus_bus_get_connection(bus));
    ibus_factory_add_engine(factory, "scroll-pinyin", scroll_get_type());
    if (ibus_bus_request_name(bus, "org.freedesktop.IBus.ScrollPinyin", 0) != 1) return 3;
    ibus_main();
    g_object_unref(factory);
    g_object_unref(bus);
    api->finalize();
    return 0;
}
