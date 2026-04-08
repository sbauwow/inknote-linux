"""InkNote — GTK4/libadwaita markdown note app for Linux phones."""

from __future__ import annotations

import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk, Pango

from . import llm_client, note_store, task_parser

# ── Helpers ──────────────────────────────────────────────────────────────


def _mono(widget: Gtk.TextView | Gtk.Entry) -> None:
    if isinstance(widget, Gtk.TextView):
        widget.set_monospace(True)


# ── Note List Page ───────────────────────────────────────────────────────


class NoteRow(Gtk.Box):
    def __init__(self, meta: note_store.NoteMeta):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.meta = meta
        self.set_margin_start(12)
        self.set_margin_end(12)
        self.set_margin_top(8)
        self.set_margin_bottom(8)

        title = Gtk.Label(label=meta.title, xalign=0)
        title.add_css_class("heading")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        self.append(title)

        if meta.preview:
            preview = Gtk.Label(label=meta.preview, xalign=0)
            preview.add_css_class("dim-label")
            preview.set_ellipsize(Pango.EllipsizeMode.END)
            self.append(preview)

        info_parts = [note_store.format_date(meta.modified)]
        if meta.tags:
            info_parts.append(" ".join(f"#{t}" for t in meta.tags[:3]))
        if meta.link_count:
            info_parts.append(f"{meta.link_count} links")

        info = Gtk.Label(label="  ·  ".join(info_parts), xalign=0)
        info.add_css_class("dim-label")
        info.add_css_class("caption")
        self.append(info)


class NoteListPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win

        # Search
        self.search = Gtk.SearchEntry(placeholder_text="Search notes...")
        self.search.set_margin_start(12)
        self.search.set_margin_end(12)
        self.search.set_margin_top(8)
        self.search.connect("search-changed", self._on_search)
        self.append(self.search)

        # List
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_start(12)
        self.listbox.set_margin_end(12)
        self.listbox.set_margin_top(8)
        self.listbox.connect("row-activated", self._on_row_activated)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.listbox)
        self.append(scroll)

        self.refresh()

    def refresh(self, query: str = "") -> None:
        while row := self.listbox.get_row_at_index(0):
            self.listbox.remove(row)
        notes = note_store.search(query) if query else note_store.list_notes()
        for meta in notes:
            self.listbox.append(NoteRow(meta))

    def _on_search(self, entry: Gtk.SearchEntry) -> None:
        self.refresh(entry.get_text())

    def _on_row_activated(self, listbox: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        child = row.get_child()
        if isinstance(child, NoteRow):
            self.win.open_editor(child.meta.path)


# ── Editor Page ──────────────────────────────────────────────────────────


class EditorPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow, path=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.path = path

        # Title
        self.title_entry = Gtk.Entry(placeholder_text="Title")
        self.title_entry.add_css_class("title-2")
        self.title_entry.set_margin_start(12)
        self.title_entry.set_margin_end(12)
        self.title_entry.set_margin_top(8)
        self.append(self.title_entry)

        # Markdown toolbar
        toolbar = Gtk.Box(spacing=4)
        toolbar.set_margin_start(12)
        toolbar.set_margin_end(12)
        toolbar.set_margin_top(4)
        for label, markup in [
            ("H1", "# "), ("H2", "## "), ("B", "**"), ("I", "_"),
            ("`", "`"), ("•", "- "), ("☐", "- [ ] "), ("[[", "[["), ("#", "#"),
        ]:
            btn = Gtk.Button(label=label)
            btn.add_css_class("flat")
            btn.connect("clicked", self._insert_markup, markup)
            toolbar.append(btn)
        self.append(toolbar)

        # Body
        self.buffer = Gtk.TextBuffer()
        self.textview = Gtk.TextView(buffer=self.buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.textview.set_monospace(True)
        self.textview.set_margin_start(12)
        self.textview.set_margin_end(12)
        self.textview.set_margin_top(4)
        self.textview.set_vexpand(True)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.textview)
        self.append(scroll)

        # Links section
        self.links_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.links_box.set_margin_start(12)
        self.links_box.set_margin_end(12)
        self.links_box.set_margin_bottom(8)
        self.append(self.links_box)

        # Load
        if path and path.exists():
            title, body = note_store.read_note(path)
            self.title_entry.set_text(title)
            self.buffer.set_text(body)
            self._show_links(body)

    def _insert_markup(self, btn: Gtk.Button, markup: str) -> None:
        self.buffer.insert_at_cursor(markup)
        self.textview.grab_focus()

    def _show_links(self, content: str) -> None:
        while child := self.links_box.get_first_child():
            self.links_box.remove(child)

        wikilinks = note_store.extract_wikilinks(content)
        backlinks = note_store.get_backlinks(self.title_entry.get_text())

        if not wikilinks and not backlinks:
            return

        if wikilinks:
            lbl = Gtk.Label(label="Links", xalign=0)
            lbl.add_css_class("heading")
            self.links_box.append(lbl)
            for link in wikilinks:
                btn = Gtk.Button(label=f"→ {link}")
                btn.add_css_class("flat")
                btn.connect("clicked", self._on_link_clicked, link)
                self.links_box.append(btn)

        if backlinks:
            lbl = Gtk.Label(label="Backlinks", xalign=0)
            lbl.add_css_class("heading")
            self.links_box.append(lbl)
            for bl in backlinks:
                btn = Gtk.Button(label=f"← {bl.title}")
                btn.add_css_class("flat")
                btn.connect("clicked", self._on_backlink_clicked, bl.path)
                self.links_box.append(btn)

    def _on_link_clicked(self, btn: Gtk.Button, target: str) -> None:
        self.save()
        resolved = note_store.resolve_wikilink(target)
        if resolved:
            self.win.open_editor(resolved)
        else:
            path = note_store.create_from_wikilink(target)
            self.win.open_editor(path)

    def _on_backlink_clicked(self, btn: Gtk.Button, path) -> None:
        self.save()
        self.win.open_editor(path)

    def save(self) -> None:
        title = self.title_entry.get_text().strip()
        start, end = self.buffer.get_bounds()
        body = self.buffer.get_text(start, end, True)
        if title or body.strip():
            self.path = note_store.save_note(title, body, self.path)

    def delete(self) -> None:
        if self.path:
            note_store.delete_note(self.path)


# ── Planner Page ─────────────────────────────────────────────────────────


class PlannerPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win

        # Quick templates
        tmpl_box = Gtk.Box(spacing=8)
        tmpl_box.set_margin_start(12)
        tmpl_box.set_margin_end(12)
        tmpl_box.set_margin_top(8)
        for name in task_parser.TEMPLATES:
            btn = Gtk.Button(label=name)
            btn.add_css_class("pill")
            btn.connect("clicked", self._on_template, name)
            tmpl_box.append(btn)
        self.append(tmpl_box)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.content.set_margin_start(12)
        self.content.set_margin_end(12)
        self.content.set_margin_top(8)
        scroll.set_child(self.content)
        self.append(scroll)

        self.refresh()

    def refresh(self) -> None:
        while child := self.content.get_first_child():
            self.content.remove(child)

        # Frog
        frog = task_parser.todays_frog()
        if frog:
            frog_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            lbl = Gtk.Label(label="Today's Frog", xalign=0)
            lbl.add_css_class("title-3")
            frog_box.append(lbl)
            frog_lbl = Gtk.Label(label=f"({frog.priority}) {frog.text}", xalign=0, wrap=True)
            frog_lbl.add_css_class("heading")
            frog_box.append(frog_lbl)
            self.content.append(frog_box)

        # ABCDE board
        by_prio = task_parser.tasks_by_priority()
        labels = {"A": "Must Do", "B": "Should Do", "C": "Nice to Do", "D": "Delegate", "E": "Eliminate"}
        for p in "ABCDE":
            tasks = by_prio.get(p, [])
            if not tasks:
                continue
            lbl = Gtk.Label(label=f"{p} — {labels[p]} ({len(tasks)})", xalign=0)
            lbl.add_css_class("title-4")
            lbl.set_margin_top(8)
            self.content.append(lbl)
            for t in tasks:
                check = Gtk.CheckButton(label=t.text, active=t.done)
                check.connect("toggled", self._on_toggle, t)
                self.content.append(check)

    def _on_toggle(self, check: Gtk.CheckButton, task: task_parser.TracyTask) -> None:
        task_parser.toggle_task(task)
        GLib.idle_add(self.refresh)

    def _on_template(self, btn: Gtk.Button, name: str) -> None:
        fn = task_parser.TEMPLATES[name]
        body = fn()
        title = body.splitlines()[0].removeprefix("# ").strip()
        path = note_store.save_note(title, body)
        self.win.open_editor(path)


# ── Tags Page ────────────────────────────────────────────────────────────


class TagsPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_start(12)
        self.listbox.set_margin_end(12)
        self.listbox.set_margin_top(8)
        self.listbox.connect("row-activated", self._on_tag_activated)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.listbox)
        self.append(scroll)

        self.refresh()

    def refresh(self) -> None:
        while row := self.listbox.get_row_at_index(0):
            self.listbox.remove(row)
        for tag, count in note_store.all_tags().items():
            box = Gtk.Box(spacing=8)
            box.set_margin_start(12)
            box.set_margin_end(12)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            lbl = Gtk.Label(label=f"#{tag}", xalign=0, hexpand=True)
            lbl.add_css_class("heading")
            box.append(lbl)
            cnt = Gtk.Label(label=str(count))
            cnt.add_css_class("dim-label")
            box.append(cnt)
            box._tag = tag
            self.listbox.append(box)

    def _on_tag_activated(self, listbox: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        child = row.get_child()
        if hasattr(child, "_tag"):
            self.win.show_tag_notes(child._tag)


class TagNotesPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow, tag: str):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win

        lbl = Gtk.Label(label=f"#{tag}", xalign=0)
        lbl.add_css_class("title-2")
        lbl.set_margin_start(12)
        lbl.set_margin_top(8)
        self.append(lbl)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_start(12)
        self.listbox.set_margin_end(12)
        self.listbox.set_margin_top(8)
        self.listbox.connect("row-activated", self._on_row)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.listbox)
        self.append(scroll)

        for meta in note_store.find_by_tag(tag):
            self.listbox.append(NoteRow(meta))

    def _on_row(self, listbox: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        child = row.get_child()
        if isinstance(child, NoteRow):
            self.win.open_editor(child.meta.path)


# ── Chat Page ────────────────────────────────────────────────────────────


class ChatPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.history: list[tuple[str, str]] = []  # (role, text)

        # Chat display
        self.chat_view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.chat_view.set_margin_start(12)
        self.chat_view.set_margin_end(12)
        self.chat_view.set_margin_top(8)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.chat_view)
        self.append(scroll)

        # Input
        input_box = Gtk.Box(spacing=8)
        input_box.set_margin_start(12)
        input_box.set_margin_end(12)
        input_box.set_margin_top(4)
        input_box.set_margin_bottom(8)

        self.entry = Gtk.Entry(placeholder_text="Ask your notes...", hexpand=True)
        self.entry.connect("activate", self._on_send)
        input_box.append(self.entry)

        send_btn = Gtk.Button(label="Send")
        send_btn.add_css_class("suggested-action")
        send_btn.connect("clicked", self._on_send)
        input_box.append(send_btn)
        self.append(input_box)

        if not llm_client.has_api_key():
            buf = self.chat_view.get_buffer()
            buf.set_text("No API key set. Add one in Settings to use AI chat.")

    def _on_send(self, *args) -> None:
        question = self.entry.get_text().strip()
        if not question:
            return
        self.entry.set_text("")
        self._append_message("You", question)

        context = note_store.gather_context(question)

        def do_ask():
            answer = llm_client.ask(question, context)
            GLib.idle_add(self._append_message, "InkNote", answer)

        threading.Thread(target=do_ask, daemon=True).start()

    def _append_message(self, role: str, text: str) -> None:
        buf = self.chat_view.get_buffer()
        end = buf.get_end_iter()
        if buf.get_char_count() > 0:
            buf.insert(end, "\n\n")
            end = buf.get_end_iter()
        buf.insert(end, f"{role}:\n{text}")


# ── Settings Page ────────────────────────────────────────────────────────


class SettingsPage(Gtk.Box):
    def __init__(self, win: InkNoteWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.win = win
        self.set_margin_start(12)
        self.set_margin_end(12)
        self.set_margin_top(12)

        # API key
        lbl = Gtk.Label(label="Anthropic API Key", xalign=0)
        lbl.add_css_class("heading")
        self.append(lbl)

        self.key_entry = Gtk.PasswordEntry(show_peek_icon=True, placeholder_text="sk-ant-...")
        key = llm_client.get_api_key()
        if key:
            self.key_entry.set_text(key)
        self.key_entry.connect("changed", self._on_key_changed)
        self.append(self.key_entry)

        # Stats
        notes = note_store.list_notes()
        tags = note_store.all_tags()
        total_links = sum(n.link_count for n in notes)

        stats_lbl = Gtk.Label(xalign=0)
        stats_lbl.add_css_class("dim-label")
        stats_lbl.set_text(
            f"{len(notes)} notes  ·  {len(tags)} tags  ·  {total_links} wikilinks\n"
            f"Notes: {note_store._notes_dir()}"
        )
        self.append(stats_lbl)

    def _on_key_changed(self, entry: Gtk.PasswordEntry) -> None:
        llm_client.set_api_key(entry.get_text().strip())


# ── Main Window ──────────────────────────────────────────────────────────


class InkNoteWindow(Adw.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="InkNote", default_width=400, default_height=700)

        self.nav = Adw.NavigationView()
        self.set_content(self.nav)

        self._show_main()

    def _show_main(self) -> None:
        page = Adw.NavigationPage(title="InkNote")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        # Header
        header = Adw.HeaderBar()
        new_btn = Gtk.Button(label="New")
        new_btn.add_css_class("suggested-action")
        new_btn.connect("clicked", lambda _: self.open_editor(None))
        header.pack_end(new_btn)
        box.append(header)

        # Content — note list
        self.note_list = NoteListPage(self)
        box.append(self.note_list)

        # Bottom nav
        nav_bar = Gtk.Box(spacing=0, homogeneous=True)
        nav_bar.add_css_class("toolbar")
        for label, callback in [
            ("Daily", self._on_daily),
            ("Planner", self._on_planner),
            ("Tags", self._on_tags),
            ("Chat", self._on_chat),
            ("Settings", self._on_settings),
        ]:
            btn = Gtk.Button(label=label)
            btn.add_css_class("flat")
            btn.connect("clicked", callback)
            nav_bar.append(btn)
        box.append(nav_bar)

        page.set_child(box)
        self.nav.push(page)

    def open_editor(self, path) -> None:
        editor = EditorPage(self, path)
        page = Adw.NavigationPage(title="Edit" if path else "New Note")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = Adw.HeaderBar()

        save_btn = Gtk.Button(label="Save")
        save_btn.add_css_class("suggested-action")

        def on_save(_):
            editor.save()
            self.nav.pop()
            self.note_list.refresh()

        save_btn.connect("clicked", on_save)
        header.pack_end(save_btn)

        if path:
            del_btn = Gtk.Button(label="Delete")
            del_btn.add_css_class("destructive-action")

            def on_del(_):
                editor.delete()
                self.nav.pop()
                self.note_list.refresh()

            del_btn.connect("clicked", on_del)
            header.pack_end(del_btn)

        box.append(header)
        box.append(editor)
        page.set_child(box)
        self.nav.push(page)

    def _push_page(self, title: str, content: Gtk.Widget) -> None:
        page = Adw.NavigationPage(title=title)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Adw.HeaderBar())
        box.append(content)
        page.set_child(box)
        self.nav.push(page)

    def show_tag_notes(self, tag: str) -> None:
        self._push_page(f"#{tag}", TagNotesPage(self, tag))

    def _on_daily(self, *a) -> None:
        path = note_store.daily_note()
        self.open_editor(path)

    def _on_planner(self, *a) -> None:
        self._push_page("Planner", PlannerPage(self))

    def _on_tags(self, *a) -> None:
        self._push_page("Tags", TagsPage(self))

    def _on_chat(self, *a) -> None:
        self._push_page("Chat", ChatPage(self))

    def _on_settings(self, *a) -> None:
        self._push_page("Settings", SettingsPage(self))


# ── Application ──────────────────────────────────────────────────────────


class InkNoteApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.inknote.linux", flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self) -> None:
        win = InkNoteWindow(self)
        win.present()


def main() -> None:
    app = InkNoteApp()
    app.run(sys.argv)
