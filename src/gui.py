"""Tkinter desktop GUI for the Smart University Timetable Generator."""

from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .ai_assistant import AIProposal, DEFAULT_GEMINI_MODEL, GeminiTimetableAssistant
from .classroom import Classroom
from .course import Course
from .instructor import Instructor
from .paths import asset_path
from .scheduler import TimetableScheduler
from .storage import DEFAULT_SAMPLE_PATH, DatabaseStorage, TimetableExporter
from .timeslot import StudentSection, TimeSlot, intervals_overlap
from .timetable import Conflict, SchedulingDataset, Timetable, TimetableEntry

# Palette — clean light academic theme
BG_APP = "#f1f5f9"
BG_CARD = "#ffffff"
BG_HEADER = "#0f172a"
BG_LECTURE = "#eff6ff"
FG_LECTURE = "#1e3a8a"
BD_LECTURE = "#93c5fd"
BG_LAB = "#f0fdfa"
FG_LAB = "#115e59"
BD_LAB = "#5eead4"
BG_CONFLICT = "#fee2e2"
FG_CONFLICT = "#991b1b"
BD_CONFLICT = "#f87171"
BG_FREE = "#f8fafc"
TEXT_DARK = "#0f172a"
TEXT_MUTED = "#475569"
ACCENT = "#2563eb"
SUCCESS = "#059669"
DANGER = "#dc2626"
WARN = "#d97706"

ALL_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class TimetableApp:
    """Main Tkinter desktop application controller and view."""

    def __init__(self, root: tk.Tk, storage: DatabaseStorage | None = None) -> None:
        self.root = root
        self.root.title("Smart University Timetable Generator — CSE-301 Lab #12")
        self.root.geometry("1360x840")
        self.root.minsize(1100, 680)
        self.root.configure(bg=BG_APP)

        self.storage = storage if storage is not None else DatabaseStorage()
        self.dataset: SchedulingDataset = self.storage.seed_from_json_if_empty(DEFAULT_SAMPLE_PATH)
        self.timetable: Timetable = self.storage.load_timetable(self.dataset)
        if not self.timetable.entries:
            # Automatically generate an initial approved schedule so the app opens populated.
            res = TimetableScheduler(self.dataset).generate()
            self.timetable = res.timetable
            self.storage.save_timetable(self.timetable)

        self.assistant = GeminiTimetableAssistant()
        self.current_proposal: AIProposal | None = None
        self._window_icon_photo = None
        self._header_logo_photo = None

        self._load_logo_assets()
        self._setup_styles()
        self._build_header()
        self._build_notebook()
        self._build_status_bar()
        self.refresh_all_views()

    def _load_logo_assets(self) -> None:
        logo_png = asset_path("logo.png")
        logo_ico = asset_path("logo.ico")
        if logo_ico.exists():
            try:
                self.root.iconbitmap(str(logo_ico))
            except tk.TclError:
                pass
        if not logo_png.exists():
            return
        try:
            from PIL import Image, ImageDraw, ImageTk

            raw = Image.open(logo_png).convert("RGBA")
            # Window icon (64x64)
            icon_img = raw.resize((64, 64), Image.Resampling.LANCZOS)
            self._window_icon_photo = ImageTk.PhotoImage(icon_img)
            self.root.iconphoto(True, self._window_icon_photo)

            # Circular white badge logo for dark header (50x50 with anti-aliased circle)
            badge_size = 50
            canvas = Image.new("RGBA", (badge_size * 2, badge_size * 2), (0, 0, 0, 0))
            draw = ImageDraw.Draw(canvas)
            draw.ellipse([2, 2, badge_size * 2 - 3, badge_size * 2 - 3], fill=(255, 255, 255, 255))
            inner = raw.resize((badge_size * 2 - 12, badge_size * 2 - 12), Image.Resampling.LANCZOS)
            canvas.paste(inner, (6, 6), inner)
            badge = canvas.resize((badge_size, badge_size), Image.Resampling.LANCZOS)
            self._header_logo_photo = ImageTk.PhotoImage(badge)
        except Exception:
            try:
                fallback = tk.PhotoImage(file=str(logo_png))
                self._window_icon_photo = fallback
                self.root.iconphoto(True, fallback)
                self._header_logo_photo = fallback.subsample(4, 4)
            except tk.TclError:
                self._header_logo_photo = None

    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", font=("Segoe UI", 9), background=BG_APP, foreground=TEXT_DARK)
        style.configure("TFrame", background=BG_APP)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_APP, foreground=TEXT_DARK)
        style.configure("Card.TLabel", background=BG_CARD, foreground=TEXT_DARK)
        style.configure("Muted.TLabel", background=BG_CARD, foreground=TEXT_MUTED, font=("Segoe UI", 8))
        style.configure("TLabelframe", background=BG_CARD, bordercolor="#cbd5e1")
        style.configure("TLabelframe.Label", background=BG_CARD, foreground=TEXT_DARK, font=("Segoe UI", 9, "bold"))

        style.configure("TNotebook", background=BG_APP, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 7), font=("Segoe UI", 9, "bold"))
        style.map("TNotebook.Tab", background=[("selected", BG_CARD)], foreground=[("selected", ACCENT)])

        style.configure("Primary.TButton", background=ACCENT, foreground="#ffffff", padding=(10, 5), font=("Segoe UI", 9, "bold"))
        style.map("Primary.TButton", background=[("active", "#1d4ed8"), ("disabled", "#94a3b8")])
        style.configure("Success.TButton", background=SUCCESS, foreground="#ffffff", padding=(10, 5), font=("Segoe UI", 9, "bold"))
        style.map("Success.TButton", background=[("active", "#047857"), ("disabled", "#94a3b8")])
        style.configure("Danger.TButton", background=DANGER, foreground="#ffffff", padding=(10, 5), font=("Segoe UI", 9, "bold"))
        style.map("Danger.TButton", background=[("active", "#b91c1c"), ("disabled", "#94a3b8")])
        style.configure("TButton", padding=(9, 5))

        style.configure("Treeview", rowheight=26, background=BG_CARD, fieldbackground=BG_CARD, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#e2e8f0", foreground=TEXT_DARK)

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=BG_HEADER, height=68)
        header.pack(fill=tk.X, side=tk.TOP)
        header.pack_propagate(False)

        if self._header_logo_photo is not None:
            logo_label = tk.Label(header, image=self._header_logo_photo, bg=BG_HEADER, borderwidth=0)
            logo_label.pack(side=tk.LEFT, padx=(16, 4), pady=8)

        left = tk.Frame(header, bg=BG_HEADER)
        left.pack(side=tk.LEFT, padx=(8 if self._header_logo_photo is not None else 18, 12), pady=10)
        tk.Label(
            left,
            text="Smart University Timetable Generator",
            bg=BG_HEADER,
            fg="#ffffff",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left,
            text="UIT University  ·  CSE-301 Software Construction & Development  ·  Lab #12  ·  M.Anas (24SP-019-SE)",
            bg=BG_HEADER,
            fg="#cbd5e1",
            font=("Segoe UI", 8),
        ).pack(anchor="w")

        self.status_badge = tk.Label(
            header,
            text="CHECKING...",
            bg="#334155",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=5,
        )
        self.status_badge.pack(side=tk.RIGHT, padx=18)

    def _build_notebook(self) -> None:
        container = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        container.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(container)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.tab_timetable = ttk.Frame(self.notebook, style="Card.TFrame")
        self.tab_courses = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)
        self.tab_instructors = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)
        self.tab_rooms = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)
        self.tab_slots = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)
        self.tab_ai = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)
        self.tab_conflicts = ttk.Frame(self.notebook, style="Card.TFrame", padding=12)

        self.notebook.add(self.tab_timetable, text="  Weekly Timetable  ")
        self.notebook.add(self.tab_courses, text="  Courses  ")
        self.notebook.add(self.tab_instructors, text="  Instructors  ")
        self.notebook.add(self.tab_rooms, text="  Classrooms  ")
        self.notebook.add(self.tab_slots, text="  Slots & Sections  ")
        self.notebook.add(self.tab_ai, text="  AI Assistant  ")
        self.notebook.add(self.tab_conflicts, text="  Validation & Conflicts  ")

        self._build_timetable_tab()
        self._build_courses_tab()
        self._build_instructors_tab()
        self._build_rooms_tab()
        self._build_slots_sections_tab()
        self._build_ai_tab()
        self._build_conflicts_tab()

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self.root, bg="#e2e8f0", height=26)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(
            bar, textvariable=self.status_var, bg="#e2e8f0", fg=TEXT_DARK, font=("Segoe UI", 8), anchor="w"
        ).pack(side=tk.LEFT, padx=12, fill=tk.X, expand=True)

        self.counts_var = tk.StringVar(value="")
        tk.Label(
            bar, textvariable=self.counts_var, bg="#e2e8f0", fg=TEXT_MUTED, font=("Segoe UI", 8), anchor="e"
        ).pack(side=tk.RIGHT, padx=12)

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    # ------------------------------------------------------------------
    # TAB 1: WEEKLY TIMETABLE
    # ------------------------------------------------------------------
    def _build_timetable_tab(self) -> None:
        toolbar = ttk.Frame(self.tab_timetable, style="Card.TFrame", padding=(12, 10))
        toolbar.pack(fill=tk.X)

        ttk.Button(toolbar, text="Generate Timetable", style="Primary.TButton", command=self.on_generate).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(toolbar, text="Validate Now", command=self.on_validate_popup).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="Load Conflict Demo", command=self.on_load_conflict_demo).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="Reset Sample Data", command=self.on_reset_sample).pack(side=tk.LEFT, padx=3)

        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        ttk.Button(toolbar, text="Save DB", command=self.on_save_all).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="Export CSV", command=self.on_export_csv).pack(side=tk.LEFT, padx=3)
        ttk.Button(toolbar, text="Export PDF", style="Success.TButton", command=self.on_export_pdf).pack(side=tk.LEFT, padx=3)

        filter_box = ttk.Frame(toolbar, style="Card.TFrame")
        filter_box.pack(side=tk.RIGHT)
        ttk.Label(filter_box, text="Filter:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 6))
        self.filter_var = tk.StringVar(value="All")
        self.filter_combo = ttk.Combobox(filter_box, textvariable=self.filter_var, state="readonly", width=26)
        self.filter_combo.pack(side=tk.LEFT)
        self.filter_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_timetable_grid())

        # Legend
        legend = tk.Frame(self.tab_timetable, bg=BG_CARD, padx=12, pady=2)
        legend.pack(fill=tk.X)
        for bg, bd, txt in [
            (BG_LECTURE, BD_LECTURE, "Lecture"),
            (BG_LAB, BD_LAB, "Laboratory"),
            (BG_CONFLICT, BD_CONFLICT, "Conflict — click to fix"),
        ]:
            chip = tk.Frame(legend, bg=bg, highlightbackground=bd, highlightthickness=1)
            chip.pack(side=tk.LEFT, padx=(0, 10), pady=2)
            tk.Label(chip, text=f"  {txt}  ", bg=bg, fg=TEXT_DARK, font=("Segoe UI", 8)).pack()
        tk.Label(
            legend,
            text="Tip: Click any class card to edit its day, time slot, classroom, or instructor.",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
        ).pack(side=tk.RIGHT)

        # Scrollable grid canvas
        wrap = ttk.Frame(self.tab_timetable, style="Card.TFrame", padding=(10, 6, 10, 10))
        wrap.pack(fill=tk.BOTH, expand=True)

        self.grid_canvas = tk.Canvas(wrap, bg=BG_CARD, highlightthickness=0)
        vsb = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=self.grid_canvas.yview)
        hsb = ttk.Scrollbar(wrap, orient=tk.HORIZONTAL, command=self.grid_canvas.xview)
        self.grid_canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.grid_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.grid_inner = tk.Frame(self.grid_canvas, bg=BG_CARD)
        self.grid_window_id = self.grid_canvas.create_window((0, 0), window=self.grid_inner, anchor="nw")
        self.grid_inner.bind(
            "<Configure>",
            lambda _e: self.grid_canvas.configure(scrollregion=self.grid_canvas.bbox("all")),
        )
        self.grid_canvas.bind(
            "<Configure>",
            lambda e: self.grid_canvas.itemconfigure(
                self.grid_window_id, width=max(e.width, self.grid_inner.winfo_reqwidth())
            ),
        )

    def _refresh_filter_options(self) -> None:
        options = ["All"]
        for sec_id in sorted(self.dataset.sections):
            options.append(f"Section: {sec_id}")
        for ins_id, ins in sorted(self.dataset.instructors.items()):
            options.append(f"Instructor: {ins_id} — {ins.name}")
        for room_no in sorted(self.dataset.classrooms):
            options.append(f"Room: {room_no}")
        self.filter_combo["values"] = options
        if self.filter_var.get() not in options:
            self.filter_var.set("All")

    def _filtered_entries(self) -> list[TimetableEntry]:
        flt = self.filter_var.get()
        entries = self.timetable.entries
        if flt.startswith("Section: "):
            sec_id = flt.replace("Section: ", "", 1)
            return [e for e in entries if e.section_id == sec_id]
        if flt.startswith("Instructor: "):
            ins_id = flt.replace("Instructor: ", "", 1).split(" — ")[0]
            return [e for e in entries if e.instructor_id == ins_id]
        if flt.startswith("Room: "):
            room_no = flt.replace("Room: ", "", 1)
            return [e for e in entries if e.room_number == room_no]
        return list(entries)

    def refresh_timetable_grid(self) -> None:
        for child in self.grid_inner.winfo_children():
            child.destroy()

        days = self.dataset.working_days
        slots = self.dataset.sorted_slots
        conflict_ids = self.timetable.conflicting_entry_ids()
        visible_entries = self._filtered_entries()

        # Header row
        tk.Label(
            self.grid_inner,
            text="Time Slot",
            bg="#1e293b",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            width=14,
            pady=9,
            relief=tk.FLAT,
        ).grid(row=0, column=0, sticky="nsew", padx=1, pady=1)

        for col, day in enumerate(days, start=1):
            tk.Label(
                self.grid_inner,
                text=day,
                bg="#1e293b",
                fg="#ffffff",
                font=("Segoe UI", 9, "bold"),
                pady=9,
                padx=8,
            ).grid(row=0, column=col, sticky="nsew", padx=1, pady=1)
            self.grid_inner.columnconfigure(col, weight=1, uniform="day", minsize=185)

        for r_idx, slot in enumerate(slots, start=1):
            time_cell = tk.Frame(self.grid_inner, bg="#e2e8f0", padx=8, pady=10)
            time_cell.grid(row=r_idx, column=0, sticky="nsew", padx=1, pady=1)
            tk.Label(time_cell, text=slot.label, bg="#e2e8f0", fg=TEXT_DARK, font=("Segoe UI", 9, "bold")).pack()
            tk.Label(time_cell, text=slot.slot_id, bg="#e2e8f0", fg=TEXT_MUTED, font=("Segoe UI", 8)).pack()

            for c_idx, day in enumerate(days, start=1):
                cell = tk.Frame(self.grid_inner, bg=BG_FREE, padx=4, pady=4, highlightbackground="#e2e8f0", highlightthickness=1)
                cell.grid(row=r_idx, column=c_idx, sticky="nsew", padx=1, pady=1)

                matches = [
                    e
                    for e in visible_entries
                    if e.day == day
                    and intervals_overlap(e.start_minutes, e.end_minutes, slot.start_minutes, slot.end_minutes)
                ]
                if not matches:
                    tk.Label(cell, text="Free", bg=BG_FREE, fg="#94a3b8", font=("Segoe UI", 8)).pack(expand=True, pady=18)
                    continue

                for entry in matches:
                    course = self.dataset.courses.get(entry.course_code)
                    ins = self.dataset.instructors.get(entry.instructor_id)
                    is_conflict = entry.entry_id in conflict_ids
                    is_lab = bool(course and course.requires_lab)

                    if is_conflict:
                        bg, fg, bd = BG_CONFLICT, FG_CONFLICT, BD_CONFLICT
                    elif is_lab:
                        bg, fg, bd = BG_LAB, FG_LAB, BD_LAB
                    else:
                        bg, fg, bd = BG_LECTURE, FG_LECTURE, BD_LECTURE

                    card = tk.Frame(
                        cell,
                        bg=bg,
                        highlightbackground=bd,
                        highlightthickness=2 if is_conflict else 1,
                        padx=6,
                        pady=4,
                        cursor="hand2",
                    )
                    card.pack(fill=tk.X, pady=2)

                    tag = " [CONFLICT]" if is_conflict else (" [LAB]" if is_lab else "")
                    line1 = tk.Label(card, text=f"{entry.course_code}{tag}  ·  {entry.room_number}", bg=bg, fg=fg, font=("Segoe UI", 8, "bold"), anchor="w")
                    line2 = tk.Label(card, text=f"{ins.name if ins else entry.instructor_id}", bg=bg, fg=TEXT_DARK, font=("Segoe UI", 8), anchor="w")
                    line3 = tk.Label(card, text=f"{entry.section_id}  |  {entry.time_label}", bg=bg, fg=TEXT_MUTED, font=("Segoe UI", 7), anchor="w")
                    for widget in (card, line1, line2, line3):
                        if widget is not card:
                            widget.pack(fill=tk.X)
                        widget.bind("<Button-1>", lambda _e, eid=entry.entry_id: self.open_edit_dialog(eid))

    def open_edit_dialog(self, entry_id: str) -> None:
        entry = self.timetable.get_entry(entry_id)
        if entry is None:
            return
        course = self.dataset.courses.get(entry.course_code)
        duration_slots = course.duration_slots if course else 1

        dlg = tk.Toplevel(self.root)
        dlg.title(f"Edit Timetable Entry — {entry.entry_id}")
        dlg.geometry("460x420")
        dlg.resizable(False, False)
        dlg.configure(bg=BG_CARD)
        dlg.grab_set()

        frame = ttk.Frame(dlg, style="Card.TFrame", padding=16)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text=f"{entry.course_code} — {course.title if course else ''}",
            style="Card.TLabel",
            font=("Segoe UI", 11, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        ttk.Label(
            frame,
            text=f"Entry ID: {entry.entry_id}  |  Section: {entry.section_id}  |  Duration: {duration_slots} slot(s)  |  Lab: {'Yes' if (course and course.requires_lab) else 'No'}",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 14))

        days = self.dataset.working_days
        slots = self.dataset.sorted_slots
        slot_labels = [f"{s.slot_id} ({s.label})" for s in slots]
        cur_slot_idx = next((i for i, s in enumerate(slots) if s.start_minutes == entry.start_minutes), 0)

        day_var = tk.StringVar(value=entry.day)
        slot_var = tk.StringVar(value=slot_labels[cur_slot_idx] if slot_labels else "")
        room_var = tk.StringVar(value=entry.room_number)
        ins_var = tk.StringVar(value=entry.instructor_id)

        fields = [
            ("Day:", ttk.Combobox(frame, textvariable=day_var, values=days, state="readonly", width=28)),
            ("Start Time Slot:", ttk.Combobox(frame, textvariable=slot_var, values=slot_labels, state="readonly", width=28)),
            ("Classroom:", ttk.Combobox(frame, textvariable=room_var, values=sorted(self.dataset.classrooms), state="readonly", width=28)),
            ("Instructor:", ttk.Combobox(frame, textvariable=ins_var, values=sorted(self.dataset.instructors), state="readonly", width=28)),
        ]
        for row_i, (label, widget) in enumerate(fields, start=2):
            ttk.Label(frame, text=label, style="Card.TLabel").grid(row=row_i, column=0, sticky="w", pady=6)
            widget.grid(row=row_i, column=1, sticky="ew", pady=6)

        msg_box = tk.Text(frame, height=7, width=50, wrap=tk.WORD, bg="#f8fafc", relief=tk.SOLID, borderwidth=1, font=("Segoe UI", 8))
        msg_box.grid(row=6, column=0, columnspan=2, sticky="nsew", pady=(10, 10))
        msg_box.insert("1.0", "Click 'Validate Proposed Edit' to check constraints before applying.")
        msg_box.configure(state=tk.DISABLED)

        def show_msg(text: str, color: str) -> None:
            msg_box.configure(state=tk.NORMAL, fg=color)
            msg_box.delete("1.0", tk.END)
            msg_box.insert("1.0", text)
            msg_box.configure(state=tk.DISABLED)

        def compute_range() -> tuple[int, int] | None:
            sel_id = slot_var.get().split(" ")[0]
            idx = next((i for i, s in enumerate(slots) if s.slot_id == sel_id), None)
            if idx is None or idx + duration_slots > len(slots):
                return None
            span = slots[idx : idx + duration_slots]
            if not all(span[i].end_minutes == span[i + 1].start_minutes for i in range(len(span) - 1)):
                return None
            return span[0].start_minutes, span[-1].end_minutes

        def do_validate() -> bool:
            rng = compute_range()
            if rng is None:
                show_msg(f"Invalid slot selection: cannot fit {duration_slots} contiguous slot(s) starting here.", DANGER)
                return False
            _, conflicts = self.timetable.validate_edit(
                entry_id,
                new_day=day_var.get(),
                new_start_minutes=rng[0],
                new_end_minutes=rng[1],
                new_room_number=room_var.get(),
                new_instructor_id=ins_var.get(),
            )
            if conflicts:
                show_msg("REJECTED — Conflicts detected:\n" + "\n".join(f"• {c}" for c in conflicts), DANGER)
                return False
            show_msg("VALID — No scheduling conflicts detected. Safe to apply.", SUCCESS)
            return True

        def do_apply() -> None:
            rng = compute_range()
            if rng is None:
                show_msg(f"Invalid slot selection: cannot fit {duration_slots} contiguous slot(s).", DANGER)
                return
            ok, conflicts = self.timetable.apply_edit(
                entry_id,
                new_day=day_var.get(),
                new_start_minutes=rng[0],
                new_end_minutes=rng[1],
                new_room_number=room_var.get(),
                new_instructor_id=ins_var.get(),
            )
            if not ok:
                show_msg("EDIT REJECTED:\n" + "\n".join(f"• {c}" for c in conflicts), DANGER)
                return
            self.storage.save_timetable(self.timetable)
            self.refresh_all_views()
            self._set_status(f"Updated {entry_id} successfully and saved to SQLite.")
            dlg.destroy()

        btn_row = ttk.Frame(frame, style="Card.TFrame")
        btn_row.grid(row=7, column=0, columnspan=2, sticky="e")
        ttk.Button(btn_row, text="Validate Proposed Edit", command=do_validate).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_row, text="Cancel", command=dlg.destroy).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_row, text="Apply Edit", style="Primary.TButton", command=do_apply).pack(side=tk.LEFT, padx=4)

    # ------------------------------------------------------------------
    # TAB 2: COURSES (FR-01)
    # ------------------------------------------------------------------
    def _build_courses_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_courses, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, style="Card.TFrame", padding=(0, 0, 10, 0))
        right = ttk.LabelFrame(paned, text="Add / Update Course", padding=12)
        paned.add(left, weight=3)
        paned.add(right, weight=1)

        cols = ("code", "title", "sessions", "duration", "instructor", "section", "lab")
        self.course_tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for cid, txt, w in [
            ("code", "Code", 88),
            ("title", "Title", 220),
            ("sessions", "Sessions/Wk", 86),
            ("duration", "Slots/Sess", 76),
            ("instructor", "Instructor", 96),
            ("section", "Section", 82),
            ("lab", "Lab?", 58),
        ]:
            self.course_tree.heading(cid, text=txt)
            self.course_tree.column(cid, width=w, anchor="w" if cid == "title" else "center")
        self.course_tree.pack(fill=tk.BOTH, expand=True)
        self.course_tree.bind("<<TreeviewSelect>>", self._on_select_course)

        self.c_code = tk.StringVar()
        self.c_title = tk.StringVar()
        self.c_sessions = tk.StringVar(value="2")
        self.c_duration = tk.StringVar(value="1")
        self.c_inst = tk.StringVar()
        self.c_sec = tk.StringVar()
        self.c_lab = tk.BooleanVar(value=False)

        form_rows = [
            ("Course Code:", ttk.Entry(right, textvariable=self.c_code, width=26)),
            ("Course Title:", ttk.Entry(right, textvariable=self.c_title, width=26)),
            ("Weekly Sessions:", ttk.Spinbox(right, from_=1, to=10, textvariable=self.c_sessions, width=24)),
            ("Slots per Session:", ttk.Spinbox(right, from_=1, to=4, textvariable=self.c_duration, width=24)),
        ]
        r = 0
        for lbl, widget in form_rows:
            ttk.Label(right, text=lbl, style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=5)
            widget.grid(row=r, column=1, sticky="ew", pady=5)
            r += 1

        ttk.Label(right, text="Instructor:", style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=5)
        self.c_inst_combo = ttk.Combobox(right, textvariable=self.c_inst, state="readonly", width=24)
        self.c_inst_combo.grid(row=r, column=1, sticky="ew", pady=5)
        r += 1

        ttk.Label(right, text="Section:", style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=5)
        self.c_sec_combo = ttk.Combobox(right, textvariable=self.c_sec, state="readonly", width=24)
        self.c_sec_combo.grid(row=r, column=1, sticky="ew", pady=5)
        r += 1

        ttk.Checkbutton(right, text="Requires Laboratory Room", variable=self.c_lab).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=8
        )
        r += 1

        btns = ttk.Frame(right, style="Card.TFrame")
        btns.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(btns, text="Save Course", style="Primary.TButton", command=self.on_save_course).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(btns, text="Delete", style="Danger.TButton", command=self.on_delete_course).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Clear", command=self._clear_course_form).pack(side=tk.LEFT, padx=4)

    def _on_select_course(self, _e=None) -> None:
        sel = self.course_tree.selection()
        if not sel:
            return
        code = self.course_tree.item(sel[0], "values")[0]
        course = self.dataset.courses.get(code)
        if not course:
            return
        self.c_code.set(course.course_code)
        self.c_title.set(course.title)
        self.c_sessions.set(str(course.weekly_sessions))
        self.c_duration.set(str(course.duration_slots))
        self.c_inst.set(course.instructor_id)
        self.c_sec.set(course.section_id)
        self.c_lab.set(course.requires_lab)

    def _clear_course_form(self) -> None:
        self.c_code.set("")
        self.c_title.set("")
        self.c_sessions.set("2")
        self.c_duration.set("1")
        self.c_lab.set(False)

    def on_save_course(self) -> None:
        try:
            course = Course(
                course_code=self.c_code.get(),
                title=self.c_title.get(),
                weekly_sessions=int(self.c_sessions.get()),
                instructor_id=self.c_inst.get(),
                section_id=self.c_sec.get(),
                requires_lab=self.c_lab.get(),
                duration_slots=int(self.c_duration.get()),
            )
        except Exception as exc:
            messagebox.showerror("Invalid Course", str(exc))
            return
        self.dataset.courses[course.course_code] = course
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Saved course {course.course_code}. Regenerate timetable to reflect updates.")

    def on_delete_course(self) -> None:
        code = self.c_code.get().strip()
        if code not in self.dataset.courses:
            return
        if not messagebox.askyesno("Delete Course", f"Remove course '{code}' and its scheduled entries?"):
            return
        del self.dataset.courses[code]
        self.timetable.entries = [e for e in self.timetable.entries if e.course_code != code]
        self.storage.save_dataset(self.dataset)
        self.storage.save_timetable(self.timetable)
        self._clear_course_form()
        self.refresh_all_views()
        self._set_status(f"Deleted course {code}.")

    # ------------------------------------------------------------------
    # TAB 3: INSTRUCTORS (FR-02)
    # ------------------------------------------------------------------
    def _build_instructors_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_instructors, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, style="Card.TFrame", padding=(0, 0, 10, 0))
        right = ttk.LabelFrame(paned, text="Add / Update Instructor & Availability", padding=12)
        paned.add(left, weight=2)
        paned.add(right, weight=2)

        cols = ("id", "name", "dept", "courses", "avail")
        self.inst_tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for cid, txt, w in [
            ("id", "ID", 72),
            ("name", "Name", 160),
            ("dept", "Department", 140),
            ("courses", "Courses", 140),
            ("avail", "Available Slots", 100),
        ]:
            self.inst_tree.heading(cid, text=txt)
            self.inst_tree.column(cid, width=w, anchor="w" if cid in ("name", "dept", "courses") else "center")
        self.inst_tree.pack(fill=tk.BOTH, expand=True)
        self.inst_tree.bind("<<TreeviewSelect>>", self._on_select_instructor)

        self.i_id = tk.StringVar()
        self.i_name = tk.StringVar()
        self.i_dept = tk.StringVar(value="Software Engineering")

        ttk.Label(right, text="Instructor ID:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(right, textvariable=self.i_id, width=28).grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(right, text="Full Name:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(right, textvariable=self.i_name, width=28).grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(right, text="Department:", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(right, textvariable=self.i_dept, width=28).grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(right, text="Availability Matrix (Day × Slot):", style="Card.TLabel", font=("Segoe UI", 9, "bold")).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 4)
        )
        self.avail_frame = ttk.Frame(right, style="Card.TFrame")
        self.avail_frame.grid(row=4, column=0, columnspan=2, sticky="nsew")
        self.avail_vars: dict[tuple[str, str], tk.BooleanVar] = {}

        quick_row = ttk.Frame(right, style="Card.TFrame")
        quick_row.grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 4))
        ttk.Button(quick_row, text="Select All", command=lambda: self._set_all_avail(True)).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(quick_row, text="Clear All", command=lambda: self._set_all_avail(False)).pack(side=tk.LEFT, padx=4)

        btn_row = ttk.Frame(right, style="Card.TFrame")
        btn_row.grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(btn_row, text="Save Instructor", style="Primary.TButton", command=self.on_save_instructor).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(btn_row, text="Delete", style="Danger.TButton", command=self.on_delete_instructor).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_row, text="Clear Form", command=self._clear_inst_form).pack(side=tk.LEFT, padx=4)

    def _rebuild_avail_matrix(self, selected: dict[str, list[str]] | None = None) -> None:
        for w in self.avail_frame.winfo_children():
            w.destroy()
        self.avail_vars.clear()
        days = self.dataset.working_days
        slots = self.dataset.sorted_slots
        ttk.Label(self.avail_frame, text="Day", style="Muted.TLabel").grid(row=0, column=0, padx=4, pady=2)
        for c_i, s in enumerate(slots, start=1):
            ttk.Label(self.avail_frame, text=s.slot_id, style="Muted.TLabel").grid(row=0, column=c_i, padx=4, pady=2)
        for r_i, day in enumerate(days, start=1):
            ttk.Label(self.avail_frame, text=day[:3], style="Card.TLabel").grid(row=r_i, column=0, sticky="w", padx=4, pady=1)
            day_set = set((selected or {}).get(day, []))
            for c_i, s in enumerate(slots, start=1):
                var = tk.BooleanVar(value=s.slot_id in day_set)
                self.avail_vars[(day, s.slot_id)] = var
                ttk.Checkbutton(self.avail_frame, variable=var).grid(row=r_i, column=c_i, padx=3)

    def _set_all_avail(self, value: bool) -> None:
        for var in self.avail_vars.values():
            var.set(value)

    def _on_select_instructor(self, _e=None) -> None:
        sel = self.inst_tree.selection()
        if not sel:
            return
        iid = self.inst_tree.item(sel[0], "values")[0]
        ins = self.dataset.instructors.get(iid)
        if not ins:
            return
        self.i_id.set(ins.instructor_id)
        self.i_name.set(ins.name)
        self.i_dept.set(ins.department)
        self._rebuild_avail_matrix(ins.available_slots)

    def _clear_inst_form(self) -> None:
        self.i_id.set("")
        self.i_name.set("")
        self.i_dept.set("Software Engineering")
        self._rebuild_avail_matrix({})

    def on_save_instructor(self) -> None:
        avail: dict[str, list[str]] = {}
        for (day, sid), var in self.avail_vars.items():
            if var.get():
                avail.setdefault(day, []).append(sid)
        try:
            ins = Instructor(
                instructor_id=self.i_id.get(),
                name=self.i_name.get(),
                department=self.i_dept.get(),
                available_slots=avail,
            )
        except Exception as exc:
            messagebox.showerror("Invalid Instructor", str(exc))
            return
        self.dataset.instructors[ins.instructor_id] = ins
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Saved instructor {ins.instructor_id} ({ins.name}).")

    def on_delete_instructor(self) -> None:
        iid = self.i_id.get().strip()
        if iid not in self.dataset.instructors:
            return
        used_by = [c.course_code for c in self.dataset.courses.values() if c.instructor_id == iid]
        if used_by:
            messagebox.showwarning(
                "Instructor In Use",
                f"Cannot delete {iid}: assigned to course(s) {', '.join(used_by)}. Reassign or remove them first.",
            )
            return
        del self.dataset.instructors[iid]
        self.storage.save_dataset(self.dataset)
        self._clear_inst_form()
        self.refresh_all_views()
        self._set_status(f"Deleted instructor {iid}.")

    # ------------------------------------------------------------------
    # TAB 4: CLASSROOMS (FR-03)
    # ------------------------------------------------------------------
    def _build_rooms_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_rooms, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, style="Card.TFrame", padding=(0, 0, 10, 0))
        right = ttk.LabelFrame(paned, text="Add / Update Classroom", padding=12)
        paned.add(left, weight=3)
        paned.add(right, weight=1)

        self.room_tree = ttk.Treeview(left, columns=("room", "capacity", "type"), show="headings", selectmode="browse")
        for cid, txt, w in [("room", "Room Number", 150), ("capacity", "Capacity", 110), ("type", "Room Type", 140)]:
            self.room_tree.heading(cid, text=txt)
            self.room_tree.column(cid, width=w, anchor="center")
        self.room_tree.pack(fill=tk.BOTH, expand=True)
        self.room_tree.bind("<<TreeviewSelect>>", self._on_select_room)

        self.r_num = tk.StringVar()
        self.r_cap = tk.StringVar(value="40")
        self.r_type = tk.StringVar(value="lecture")

        ttk.Label(right, text="Room Number:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(right, textvariable=self.r_num, width=22).grid(row=0, column=1, sticky="ew", pady=6)
        ttk.Label(right, text="Capacity:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Spinbox(right, from_=1, to=500, textvariable=self.r_cap, width=20).grid(row=1, column=1, sticky="ew", pady=6)
        ttk.Label(right, text="Room Type:", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=6)
        ttk.Combobox(right, textvariable=self.r_type, values=["lecture", "lab"], state="readonly", width=20).grid(row=2, column=1, sticky="ew", pady=6)

        btns = ttk.Frame(right, style="Card.TFrame")
        btns.grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 0))
        ttk.Button(btns, text="Save Room", style="Primary.TButton", command=self.on_save_room).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(btns, text="Delete", style="Danger.TButton", command=self.on_delete_room).pack(side=tk.LEFT, padx=4)

    def _on_select_room(self, _e=None) -> None:
        sel = self.room_tree.selection()
        if not sel:
            return
        rno = self.room_tree.item(sel[0], "values")[0]
        room = self.dataset.classrooms.get(rno)
        if not room:
            return
        self.r_num.set(room.room_number)
        self.r_cap.set(str(room.capacity))
        self.r_type.set(room.room_type)

    def on_save_room(self) -> None:
        try:
            room = Classroom(self.r_num.get(), int(self.r_cap.get()), self.r_type.get())
        except Exception as exc:
            messagebox.showerror("Invalid Classroom", str(exc))
            return
        self.dataset.classrooms[room.room_number] = room
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Saved classroom {room.room_number}.")

    def on_delete_room(self) -> None:
        rno = self.r_num.get().strip()
        if rno not in self.dataset.classrooms:
            return
        if not messagebox.askyesno("Delete Room", f"Delete classroom '{rno}'?"):
            return
        del self.dataset.classrooms[rno]
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Deleted classroom {rno}.")

    # ------------------------------------------------------------------
    # TAB 5: SLOTS & SECTIONS (FR-04)
    # ------------------------------------------------------------------
    def _build_slots_sections_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_slots, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.LabelFrame(paned, text="Working Days & Time Slots", padding=12)
        right = ttk.LabelFrame(paned, text="Student Sections", padding=12)
        paned.add(left, weight=3)
        paned.add(right, weight=2)

        # Working days
        days_row = ttk.Frame(left, style="Card.TFrame")
        days_row.pack(fill=tk.X, pady=(0, 8))
        self.day_vars: dict[str, tk.BooleanVar] = {}
        for d in ALL_WEEKDAYS:
            v = tk.BooleanVar(value=d in self.dataset.working_days)
            self.day_vars[d] = v
            ttk.Checkbutton(days_row, text=d[:3], variable=v).pack(side=tk.LEFT, padx=4)
        ttk.Button(days_row, text="Apply Days", command=self.on_save_days).pack(side=tk.RIGHT)

        self.slot_tree = ttk.Treeview(left, columns=("id", "start", "end"), show="headings", height=10)
        for cid, txt, w in [("id", "Slot ID", 100), ("start", "Start (HH:MM)", 120), ("end", "End (HH:MM)", 120)]:
            self.slot_tree.heading(cid, text=txt)
            self.slot_tree.column(cid, width=w, anchor="center")
        self.slot_tree.pack(fill=tk.BOTH, expand=True, pady=6)

        sf = ttk.Frame(left, style="Card.TFrame")
        sf.pack(fill=tk.X, pady=(4, 0))
        self.sl_id = tk.StringVar()
        self.sl_start = tk.StringVar(value="15:00")
        self.sl_end = tk.StringVar(value="16:00")
        ttk.Label(sf, text="ID:", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Entry(sf, textvariable=self.sl_id, width=6).pack(side=tk.LEFT, padx=3)
        ttk.Label(sf, text="Start:", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Entry(sf, textvariable=self.sl_start, width=7).pack(side=tk.LEFT, padx=3)
        ttk.Label(sf, text="End:", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Entry(sf, textvariable=self.sl_end, width=7).pack(side=tk.LEFT, padx=3)
        ttk.Button(sf, text="Add Slot", style="Primary.TButton", command=self.on_add_slot).pack(side=tk.LEFT, padx=4)
        ttk.Button(sf, text="Remove", style="Danger.TButton", command=self.on_remove_slot).pack(side=tk.LEFT, padx=2)

        # Sections
        self.sec_tree = ttk.Treeview(right, columns=("id", "name", "count"), show="headings", height=10)
        for cid, txt, w in [("id", "Section ID", 100), ("name", "Name", 150), ("count", "Students", 80)]:
            self.sec_tree.heading(cid, text=txt)
            self.sec_tree.column(cid, width=w, anchor="center")
        self.sec_tree.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        self.sec_tree.bind("<<TreeviewSelect>>", self._on_select_section)

        self.sec_id = tk.StringVar()
        self.sec_name = tk.StringVar()
        self.sec_count = tk.StringVar(value="35")
        sform = ttk.Frame(right, style="Card.TFrame")
        sform.pack(fill=tk.X)
        ttk.Label(sform, text="ID:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(sform, textvariable=self.sec_id, width=20).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Label(sform, text="Name:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(sform, textvariable=self.sec_name, width=20).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Label(sform, text="Students:", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Spinbox(sform, from_=1, to=300, textvariable=self.sec_count, width=18).grid(row=2, column=1, sticky="ew", pady=3)

        sbtns = ttk.Frame(right, style="Card.TFrame")
        sbtns.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(sbtns, text="Save Section", style="Primary.TButton", command=self.on_save_section).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(sbtns, text="Delete", style="Danger.TButton", command=self.on_delete_section).pack(side=tk.LEFT, padx=4)

    def _on_select_section(self, _e=None) -> None:
        sel = self.sec_tree.selection()
        if not sel:
            return
        sid = self.sec_tree.item(sel[0], "values")[0]
        sec = self.dataset.sections.get(sid)
        if not sec:
            return
        self.sec_id.set(sec.section_id)
        self.sec_name.set(sec.name)
        self.sec_count.set(str(sec.student_count))

    def on_save_days(self) -> None:
        days = [d for d in ALL_WEEKDAYS if self.day_vars[d].get()]
        if not days:
            messagebox.showerror("Invalid Days", "Select at least one working day.")
            return
        self.dataset.working_days = days
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Updated working days: {', '.join(days)}.")

    def on_add_slot(self) -> None:
        try:
            slot = TimeSlot(self.sl_id.get(), self.sl_start.get(), self.sl_end.get())
        except Exception as exc:
            messagebox.showerror("Invalid Slot", str(exc))
            return
        if slot.slot_id in self.dataset.slot_lookup:
            messagebox.showerror("Duplicate Slot", f"Slot ID '{slot.slot_id}' already exists.")
            return
        for existing in self.dataset.time_slots:
            if slot.overlaps(existing):
                messagebox.showerror("Overlapping Slot", f"Overlaps existing slot {existing.slot_id} ({existing.label}).")
                return
        self.dataset.time_slots.append(slot)
        self.storage.save_dataset(self.dataset)
        self.sl_id.set("")
        self.refresh_all_views()
        self._set_status(f"Added time slot {slot.slot_id} ({slot.label}).")

    def on_remove_slot(self) -> None:
        sel = self.slot_tree.selection()
        if not sel:
            return
        sid = self.slot_tree.item(sel[0], "values")[0]
        self.dataset.time_slots = [s for s in self.dataset.time_slots if s.slot_id != sid]
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Removed time slot {sid}.")

    def on_save_section(self) -> None:
        try:
            sec = StudentSection(self.sec_id.get(), self.sec_name.get(), int(self.sec_count.get()))
        except Exception as exc:
            messagebox.showerror("Invalid Section", str(exc))
            return
        self.dataset.sections[sec.section_id] = sec
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Saved section {sec.section_id}.")

    def on_delete_section(self) -> None:
        sid = self.sec_id.get().strip()
        if sid not in self.dataset.sections:
            return
        used = [c.course_code for c in self.dataset.courses.values() if c.section_id == sid]
        if used:
            messagebox.showwarning("Section In Use", f"Cannot delete {sid}: referenced by {', '.join(used)}.")
            return
        del self.dataset.sections[sid]
        self.storage.save_dataset(self.dataset)
        self.refresh_all_views()
        self._set_status(f"Deleted section {sid}.")

    # ------------------------------------------------------------------
    # TAB 6: AI TIMETABLE ASSISTANT (Google Gemini Free API)
    # ------------------------------------------------------------------
    def _build_ai_tab(self) -> None:
        top = ttk.LabelFrame(self.tab_ai, text="Google Gemini Free API Configuration", padding=10)
        top.pack(fill=tk.X, pady=(0, 10))

        self.gemini_key_var = tk.StringVar(value=os.getenv("GEMINI_API_KEY", ""))
        self.gemini_model_var = tk.StringVar(value=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL))

        ttk.Label(top, text="GEMINI_API_KEY:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 6))
        ttk.Entry(top, textvariable=self.gemini_key_var, show="*", width=38).pack(side=tk.LEFT, padx=(0, 12))
        ttk.Label(top, text="Model:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 6))
        ttk.Combobox(
            top,
            textvariable=self.gemini_model_var,
            values=["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"],
            width=18,
        ).pack(side=tk.LEFT, padx=(0, 10))
        self.ai_key_status = ttk.Label(top, text="", style="Muted.TLabel")
        self.ai_key_status.pack(side=tk.RIGHT)
        self._update_ai_key_status()

        # Request box
        req_frame = ttk.LabelFrame(self.tab_ai, text="Natural-Language Timetable Request", padding=10)
        req_frame.pack(fill=tk.X, pady=(0, 10))

        self.ai_prompt_var = tk.StringVar()
        ttk.Entry(req_frame, textvariable=self.ai_prompt_var, font=("Segoe UI", 10)).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
        )
        self.ai_ask_btn = ttk.Button(req_frame, text="Ask Gemini (Propose Edit)", style="Primary.TButton", command=self.on_ai_ask)
        self.ai_ask_btn.pack(side=tk.RIGHT)

        examples = ttk.Frame(self.tab_ai, style="Card.TFrame")
        examples.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(examples, text="Try:", style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 6))
        for sample in [
            "Move SCD-6A-1 to Tuesday morning",
            "Move COAL-6A-1 to room R-103",
            "Reschedule AI-6B-1 to Thursday afternoon",
        ]:
            ttk.Button(examples, text=sample, command=lambda s=sample: self.ai_prompt_var.set(s)).pack(side=tk.LEFT, padx=3)

        # Proposal review panel
        review = ttk.LabelFrame(self.tab_ai, text="Proposal Review & Constraint Validation Gate (Never Auto-Applied)", padding=10)
        review.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.ai_verdict = tk.Label(
            review,
            text="No AI proposal yet. Enter a request above — Gemini proposes, Python validates.",
            bg="#f1f5f9",
            fg=TEXT_MUTED,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=10,
            pady=6,
        )
        self.ai_verdict.pack(fill=tk.X, pady=(0, 6))

        self.ai_output = tk.Text(review, height=9, wrap=tk.WORD, bg="#f8fafc", relief=tk.SOLID, borderwidth=1, font=("Consolas", 9))
        self.ai_output.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        self.ai_output.configure(state=tk.DISABLED)

        action_row = ttk.Frame(review, style="Card.TFrame")
        action_row.pack(fill=tk.X)
        self.ai_apply_btn = ttk.Button(
            action_row,
            text="Confirm & Apply Valid Proposal",
            style="Success.TButton",
            command=self.on_ai_apply,
            state=tk.DISABLED,
        )
        self.ai_apply_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.ai_reject_btn = ttk.Button(
            action_row,
            text="Discard Proposal",
            command=self.on_ai_discard,
            state=tk.DISABLED,
        )
        self.ai_reject_btn.pack(side=tk.LEFT)

        # Audit log
        log_frame = ttk.LabelFrame(self.tab_ai, text="AI Proposal Audit Log (SQLite)", padding=8)
        log_frame.pack(fill=tk.X)
        self.ai_log_tree = ttk.Treeview(
            log_frame, columns=("time", "request", "valid", "status", "notes"), show="headings", height=5
        )
        for cid, txt, w in [
            ("time", "Timestamp", 135),
            ("request", "Request", 280),
            ("valid", "Validated?", 80),
            ("status", "Decision", 120),
            ("notes", "Notes", 320),
        ]:
            self.ai_log_tree.heading(cid, text=txt)
            self.ai_log_tree.column(cid, width=w, anchor="w" if cid in ("request", "notes") else "center")
        self.ai_log_tree.pack(fill=tk.X)

    def _update_ai_key_status(self) -> None:
        key = self.gemini_key_var.get().strip()
        if key:
            self.ai_key_status.configure(text="Key loaded (session)")
        else:
            self.ai_key_status.configure(text="Set GEMINI_API_KEY in .env or here")

    def on_ai_ask(self) -> None:
        req_text = self.ai_prompt_var.get().strip()
        if not req_text:
            messagebox.showinfo("AI Assistant", "Please enter a scheduling request first.")
            return
        self._update_ai_key_status()
        self.assistant = GeminiTimetableAssistant(
            api_key=self.gemini_key_var.get().strip(),
            model=self.gemini_model_var.get().strip() or DEFAULT_GEMINI_MODEL,
        )
        self.ai_ask_btn.configure(state=tk.DISABLED)
        self.ai_apply_btn.configure(state=tk.DISABLED)
        self.ai_reject_btn.configure(state=tk.DISABLED)
        self.ai_verdict.configure(text="Calling Google Gemini API & validating proposal...", bg="#dbeafe", fg="#1e40af")
        self._set_status("Contacting Google Gemini API...")

        snapshot = self.timetable.clone()

        def worker() -> None:
            proposal = self.assistant.propose_edit(req_text, snapshot)
            self.root.after(0, lambda: self._handle_ai_proposal(proposal))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_ai_proposal(self, proposal: AIProposal) -> None:
        self.ai_ask_btn.configure(state=tk.NORMAL)
        self.current_proposal = proposal

        lines: list[str] = []
        if proposal.is_valid:
            self.ai_verdict.configure(
                text=f"VALID PROPOSAL — Passed all 6 hard constraints ({proposal.model_used}). Review and click Confirm & Apply.",
                bg="#d1fae5",
                fg="#065f46",
            )
            self.ai_apply_btn.configure(state=tk.NORMAL)
            self.ai_reject_btn.configure(state=tk.NORMAL)
            lines.append("PROPOSED DIFF: " + proposal.summary_diff())
        elif proposal.action in ("clarify", "cannot_fulfill"):
            self.ai_verdict.configure(
                text=f"AI REQUESTED CLARIFICATION ({proposal.action.upper()}) — No changes proposed.",
                bg="#fef3c7",
                fg="#92400e",
            )
            self.ai_apply_btn.configure(state=tk.DISABLED)
            self.ai_reject_btn.configure(state=tk.NORMAL)
        else:
            self.ai_verdict.configure(
                text=f"BLOCKED — {proposal.error_message or 'Proposal failed validation.'}",
                bg=BG_CONFLICT,
                fg=FG_CONFLICT,
            )
            self.ai_apply_btn.configure(state=tk.DISABLED)
            self.ai_reject_btn.configure(state=tk.NORMAL)
            if proposal.before_entry and proposal.after_entry:
                lines.append("PROPOSED DIFF: " + proposal.summary_diff())

        if proposal.reasoning:
            lines.append(f"AI REASONING: {proposal.reasoning}")
        if proposal.ambiguity_note:
            lines.append(f"AMBIGUITY NOTE: {proposal.ambiguity_note}")
        if proposal.conflicts:
            lines.append("\nCONSTRAINT VIOLATIONS DETECTED BY PYTHON VALIDATOR:")
            for c in proposal.conflicts:
                lines.append(f"  • {c}")
        if proposal.error_message and not proposal.conflicts:
            lines.append(f"\nERROR: {proposal.error_message}")

        self.ai_output.configure(state=tk.NORMAL)
        self.ai_output.delete("1.0", tk.END)
        self.ai_output.insert("1.0", "\n".join(lines))
        self.ai_output.configure(state=tk.DISABLED)

        self.storage.log_ai_proposal(
            proposal.request_text,
            proposal.raw_proposal or {"error": proposal.error_message},
            proposal.is_valid,
            "pending_review" if proposal.is_valid else f"blocked_{proposal.action}",
            proposal.error_message or proposal.summary_diff(),
        )
        self.refresh_ai_log()
        self._set_status("AI proposal received and verified by deterministic validator.")

    def on_ai_apply(self) -> None:
        if self.current_proposal is None:
            return
        ok, conflicts = self.assistant.apply_proposal(self.current_proposal, self.timetable)
        if not ok:
            messagebox.showerror(
                "Proposal Rejected",
                "Cannot apply proposal:\n" + "\n".join(f"• {c}" for c in conflicts),
            )
            return
        self.storage.save_timetable(self.timetable)
        self.storage.log_ai_proposal(
            self.current_proposal.request_text,
            self.current_proposal.raw_proposal,
            True,
            "applied",
            self.current_proposal.summary_diff(),
        )
        self.current_proposal = None
        self.ai_apply_btn.configure(state=tk.DISABLED)
        self.ai_reject_btn.configure(state=tk.DISABLED)
        self.ai_verdict.configure(text="APPLIED — Approved change saved to SQLite.", bg="#d1fae5", fg="#065f46")
        self.refresh_all_views()
        self._set_status("AI-proposed edit validated, confirmed by user, and saved.")

    def on_ai_discard(self) -> None:
        if self.current_proposal is not None:
            self.storage.log_ai_proposal(
                self.current_proposal.request_text,
                self.current_proposal.raw_proposal,
                self.current_proposal.is_valid,
                "discarded",
                "Discarded by user",
            )
        self.current_proposal = None
        self.ai_apply_btn.configure(state=tk.DISABLED)
        self.ai_reject_btn.configure(state=tk.DISABLED)
        self.ai_verdict.configure(text="Proposal discarded. Timetable unchanged.", bg="#f1f5f9", fg=TEXT_MUTED)
        self.refresh_ai_log()
        self._set_status("AI proposal discarded; approved timetable unchanged.")

    def refresh_ai_log(self) -> None:
        for item in self.ai_log_tree.get_children():
            self.ai_log_tree.delete(item)
        for row in self.storage.get_ai_audit_log():
            self.ai_log_tree.insert(
                "",
                tk.END,
                values=(
                    row["timestamp"],
                    row["request_text"],
                    "YES" if row["is_valid"] else "NO",
                    row["status"],
                    row["notes"],
                ),
            )

    # ------------------------------------------------------------------
    # TAB 7: VALIDATION & CONFLICTS (FR-08)
    # ------------------------------------------------------------------
    def _build_conflicts_tab(self) -> None:
        top = ttk.Frame(self.tab_conflicts, style="Card.TFrame")
        top.pack(fill=tk.X, pady=(0, 8))
        self.conflict_summary = ttk.Label(top, text="", style="Card.TLabel", font=("Segoe UI", 10, "bold"))
        self.conflict_summary.pack(side=tk.LEFT)
        ttk.Button(top, text="Re-Validate Timetable", style="Primary.TButton", command=self.refresh_conflicts_tab).pack(side=tk.RIGHT, padx=4)
        ttk.Button(top, text="Load Conflict Demo Scenario", command=self.on_load_conflict_demo).pack(side=tk.RIGHT, padx=4)

        self.conflict_tree = ttk.Treeview(
            self.tab_conflicts, columns=("type", "entries", "message"), show="headings"
        )
        self.conflict_tree.heading("type", text="Constraint Violation")
        self.conflict_tree.heading("entries", text="Affected Entries")
        self.conflict_tree.heading("message", text="Description")
        self.conflict_tree.column("type", width=190, anchor="center")
        self.conflict_tree.column("entries", width=180, anchor="center")
        self.conflict_tree.column("message", width=700, anchor="w")
        self.conflict_tree.pack(fill=tk.BOTH, expand=True)

    def refresh_conflicts_tab(self) -> None:
        for item in self.conflict_tree.get_children():
            self.conflict_tree.delete(item)
        conflicts = self.timetable.validate_all()
        if not conflicts:
            self.conflict_summary.configure(text="0 conflicts detected — timetable satisfies all scheduling constraints.", foreground=SUCCESS)
        else:
            self.conflict_summary.configure(
                text=f"{len(conflicts)} conflict(s) detected — timetable is marked UNAPPROVED.", foreground=DANGER
            )
            for c in conflicts:
                self.conflict_tree.insert("", tk.END, values=(c.conflict_type, ", ".join(c.entry_ids), c.message))

    # ------------------------------------------------------------------
    # GLOBAL ACTIONS
    # ------------------------------------------------------------------
    def on_generate(self) -> None:
        result = TimetableScheduler(self.dataset).generate()
        if result.success:
            self.timetable = result.timetable
            self.storage.save_timetable(self.timetable)
            self.refresh_all_views()
            self._set_status(
                f"Generated valid approved timetable ({len(self.timetable.entries)} sessions, {result.backtracks} backtracks)."
            )
        else:
            messagebox.showwarning(
                "Generation Incomplete",
                "Could not produce a conflict-free timetable:\n\n" + "\n".join(f"• {e}" for e in result.errors),
            )
            self._set_status("Generation failed — existing approved timetable was NOT overwritten.")

    def on_validate_popup(self) -> None:
        conflicts = self.timetable.validate_all()
        self.refresh_conflicts_tab()
        if not conflicts:
            self.timetable.mark_approved()
            self.storage.save_timetable(self.timetable)
            self._update_status_badge()
            messagebox.showinfo("Validation Passed", "Zero conflicts detected. Timetable is APPROVED.")
        else:
            self.notebook.select(self.tab_conflicts)
            messagebox.showwarning(
                "Conflicts Detected",
                f"Found {len(conflicts)} scheduling conflict(s):\n\n"
                + "\n".join(f"• {c}" for c in conflicts[:8]),
            )

    def on_load_conflict_demo(self) -> None:
        if not self.dataset.conflict_demo_entries:
            messagebox.showinfo("No Demo Data", "No conflict_demo_entries defined in the current dataset.")
            return
        demo_entries = [TimetableEntry.from_dict(d) for d in self.dataset.conflict_demo_entries]
        self.timetable = Timetable(self.dataset, demo_entries, is_approved=False)
        self.storage.save_timetable(self.timetable)
        self.refresh_all_views()
        self.notebook.select(self.tab_conflicts)
        self._set_status("Loaded intentional conflict demo scenario (FR-08) — observe red highlights & report.")

    def on_reset_sample(self) -> None:
        if not messagebox.askyesno("Reset Sample Data", "Reload default dataset from data/sample_data.json and regenerate timetable?"):
            return
        self.dataset, _ = DatabaseStorage.load_json_file(DEFAULT_SAMPLE_PATH)
        self.storage.save_dataset(self.dataset)
        res = TimetableScheduler(self.dataset).generate()
        self.timetable = res.timetable
        self.storage.save_timetable(self.timetable)
        self.refresh_all_views()
        self._set_status("Reset to sample dataset and regenerated approved timetable.")

    def on_save_all(self) -> None:
        self.storage.save_dataset(self.dataset)
        self.storage.save_timetable(self.timetable)
        self._set_status(f"Saved dataset and timetable to SQLite ({self.storage.db_path.name}).")

    def on_export_csv(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export Timetable as CSV",
            defaultextension=".csv",
            initialfile="weekly_timetable.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        try:
            TimetableExporter.export_csv(self.timetable, path)
            self._set_status(f"Exported CSV to {Path(path).name}.")
            messagebox.showinfo("Export Complete", f"CSV timetable saved to:\n{path}")
        except Exception as exc:
            messagebox.showerror("Export Failed", str(exc))

    def on_export_pdf(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export Timetable as PDF",
            defaultextension=".pdf",
            initialfile="weekly_timetable.pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not path:
            return
        try:
            TimetableExporter.export_pdf(
                self.timetable,
                path,
                filter_label=self.filter_var.get(),
            )
            self._set_status(f"Exported PDF to {Path(path).name}.")
            messagebox.showinfo("Export Complete", f"PDF timetable saved to:\n{path}")
        except Exception as exc:
            messagebox.showerror("Export Failed", str(exc))

    # ------------------------------------------------------------------
    # REFRESH ALL VIEWS
    # ------------------------------------------------------------------
    def _update_status_badge(self) -> None:
        conflicts = self.timetable.validate_all()
        if not self.timetable.entries:
            self.status_badge.configure(text="EMPTY TIMETABLE", bg=WARN, fg="#ffffff")
        elif conflicts:
            self.timetable.is_approved = False
            self.status_badge.configure(text=f"CONFLICTS: {len(conflicts)} (UNAPPROVED)", bg=DANGER, fg="#ffffff")
        elif self.timetable.is_approved:
            self.status_badge.configure(text="APPROVED  ·  0 CONFLICTS", bg=SUCCESS, fg="#ffffff")
        else:
            self.status_badge.configure(text="VALID  ·  UNAPPROVED", bg=ACCENT, fg="#ffffff")

        self.counts_var.set(
            f"{len(self.dataset.courses)} courses · {len(self.dataset.instructors)} instructors · "
            f"{len(self.dataset.classrooms)} rooms · {len(self.dataset.sections)} sections · "
            f"{len(self.timetable.entries)} scheduled sessions"
        )

    def refresh_all_views(self) -> None:
        self._refresh_filter_options()
        self.refresh_timetable_grid()
        self.refresh_conflicts_tab()
        self.refresh_ai_log()
        self._update_status_badge()

        # Courses table + dropdowns
        for item in self.course_tree.get_children():
            self.course_tree.delete(item)
        for c in sorted(self.dataset.courses.values(), key=lambda x: x.course_code):
            self.course_tree.insert(
                "", tk.END,
                values=(c.course_code, c.title, c.weekly_sessions, c.duration_slots, c.instructor_id, c.section_id, "Yes" if c.requires_lab else "No"),
            )
        inst_ids = sorted(self.dataset.instructors)
        sec_ids = sorted(self.dataset.sections)
        self.c_inst_combo["values"] = inst_ids
        self.c_sec_combo["values"] = sec_ids
        if not self.c_inst.get() and inst_ids:
            self.c_inst.set(inst_ids[0])
        if not self.c_sec.get() and sec_ids:
            self.c_sec.set(sec_ids[0])

        # Instructors table + availability matrix
        for item in self.inst_tree.get_children():
            self.inst_tree.delete(item)
        for ins in sorted(self.dataset.instructors.values(), key=lambda x: x.instructor_id):
            assigned = [c.course_code for c in self.dataset.courses.values() if c.instructor_id == ins.instructor_id]
            slot_count = sum(len(v) for v in ins.available_slots.values())
            self.inst_tree.insert(
                "", tk.END,
                values=(ins.instructor_id, ins.name, ins.department, ", ".join(assigned) or "—", slot_count),
            )
        cur_ins = self.dataset.instructors.get(self.i_id.get().strip())
        self._rebuild_avail_matrix(cur_ins.available_slots if cur_ins else {})

        # Rooms table
        for item in self.room_tree.get_children():
            self.room_tree.delete(item)
        for room in sorted(self.dataset.classrooms.values(), key=lambda x: x.room_number):
            self.room_tree.insert("", tk.END, values=(room.room_number, room.capacity, room.room_type))

        # Slots & Sections
        for d, var in self.day_vars.items():
            var.set(d in self.dataset.working_days)
        for item in self.slot_tree.get_children():
            self.slot_tree.delete(item)
        for slot in self.dataset.sorted_slots:
            self.slot_tree.insert("", tk.END, values=(slot.slot_id, slot.start_time, slot.end_time))

        for item in self.sec_tree.get_children():
            self.sec_tree.delete(item)
        for sec in sorted(self.dataset.sections.values(), key=lambda x: x.section_id):
            self.sec_tree.insert("", tk.END, values=(sec.section_id, sec.name, sec.student_count))


def launch_gui() -> None:
    root = tk.Tk()
    TimetableApp(root)
    root.mainloop()
