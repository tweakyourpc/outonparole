#!/usr/bin/env python3
"""Native desktop city picker. No web server, package install, or game-time network."""
from __future__ import annotations

import argparse
import importlib
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

import home_config
from city_library import ROOT, PRESETS, ATTRIBUTION, download, game_command, library_path, radio_stations, saved_cities, search


class CityPicker:
    def __init__(self, root: tk.Tk, binary: Path, cache: Path):
        self.root, self.binary, self.cache = root, binary, cache
        self.events = queue.Queue()
        self.busy = False
        self.rows = {}
        self.game = None
        self.log = None
        root.title("Out on Parole · Choose your city")
        root.geometry("980x860")
        root.minsize(900, 800)
        root.configure(bg="#101820")
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#101820")
        style.configure("TLabel", background="#101820", foreground="#e9e4d9", font=("DejaVu Sans", -15))
        style.configure("Muted.TLabel", foreground="#b0bbc6", font=("DejaVu Sans", -13))
        style.configure("Title.TLabel", font=("DejaVu Sans", -30, "bold"))
        style.configure("TButton", font=("DejaVu Sans", -15), padding=10)
        style.configure("Play.TButton", background="#f2ad55", foreground="#101820", font=("DejaVu Sans", -16, "bold"))
        style.configure("Treeview", background="#1b2833", fieldbackground="#1b2833", foreground="#e9e4d9", rowheight=38, font=("DejaVu Sans", -15))
        style.configure("Treeview.Heading", background="#243440", foreground="#c5cfd5", font=("DejaVu Sans", -13, "bold"))
        style.map("Treeview", background=[("selected", "#465e6c")])
        frame = ttk.Frame(root, padding=30)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="OUT ON PAROLE", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Your city. On foot. Behind the wheel.", style="Title.TLabel", wraplength=790).pack(anchor="w", pady=(8, 12))
        ttk.Label(frame, text="Start in the countryside, pick a saved district, or find a city. Everything plays offline.", wraplength=790).pack(anchor="w")
        search_row = ttk.Frame(frame)
        search_row.pack(fill="x", pady=(22, 12))
        self.query = tk.StringVar()
        self.entry = ttk.Entry(search_row, textvariable=self.query, font=("DejaVu Sans", -17))
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.entry.bind("<Return>", lambda event: self.find())
        self.search_button = ttk.Button(search_row, text="Find city", command=self.find)
        self.search_button.pack(side="left", padx=(10, 0))
        ttk.Label(frame, text="City name, e.g. Paris, France, or latitude, longitude", style="Muted.TLabel").pack(anchor="w")
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True, pady=(16, 12))
        self.table = ttk.Treeview(table_frame, columns=("city", "state"), show="headings", selectmode="browse", height=7)
        self.table.heading("city", text="CITY / DISTRICT")
        self.table.heading("state", text="AVAILABILITY")
        self.table.column("city", width=490, minwidth=320)
        self.table.column("state", width=210, stretch=False)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.table.bind("<<TreeviewSelect>>", lambda event: self.select())
        self.table.bind("<Double-1>", lambda event: self.play())
        conditions = ttk.Frame(frame)
        conditions.pack(fill="x", pady=(0, 12))
        ttk.Label(conditions, text="Weather").pack(side="left")
        self.weather = tk.StringVar(value="Clear")
        ttk.Combobox(conditions, textvariable=self.weather, values=("Clear", "Overcast", "Rain", "Fog"), state="readonly", width=13, font=("DejaVu Sans", -15)).pack(side="left", padx=(12, 24))
        ttk.Label(conditions, text="Clock").pack(side="left")
        self.clock = tk.StringVar(value="60x")
        ttk.Combobox(conditions, textvariable=self.clock, values=("Frozen", "1x", "60x", "600x", "6000x"), state="readonly", width=13, font=("DejaVu Sans", -15)).pack(side="left", padx=12)
        exploration = ttk.Frame(frame)
        exploration.pack(fill="x", pady=(0, 12))
        ttk.Label(exploration, text="Explore").pack(side="left")
        self.explore = tk.StringVar(value="Drone")
        ttk.Combobox(exploration, textvariable=self.explore, values=("Drone", "On foot"), state="readonly", width=12, font=("DejaVu Sans", -15)).pack(side="left", padx=(12, 20))
        ttk.Label(exploration, text="View").pack(side="left")
        self.view = tk.StringVar(value="Auto")
        ttk.Combobox(exploration, textvariable=self.view, values=("Auto", "Normal", "Pixel", "ASCII", "Cyber", "Cinematic"), state="readonly", width=10, font=("DejaVu Sans", -15)).pack(side="left", padx=(12, 20))
        ttk.Label(exploration, text="Driving").pack(side="left")
        self.driving = tk.StringVar(value="Easy")
        ttk.Combobox(exploration, textvariable=self.driving, values=("Easy", "Classic"), state="readonly", width=10, font=("DejaVu Sans", -15)).pack(side="left", padx=12)
        ttk.Label(exploration, text="Steer").pack(side="left", padx=(8, 0))
        self.steer = tk.StringVar(value="Mouse")
        ttk.Combobox(exploration, textvariable=self.steer, values=("Mouse", "Keys"), state="readonly", width=8, font=("DejaVu Sans", -15)).pack(side="left", padx=12)
        bottom = ttk.Frame(frame)
        bottom.pack(fill="x")
        ttk.Label(bottom, text="Time of day").pack(side="left")
        self.time = tk.StringVar(value="Day · 12:00")
        ttk.Combobox(bottom, textvariable=self.time, values=("Day · 12:00", "Dusk · 17:30", "Night · 22:00"), state="readonly", width=17, font=("DejaVu Sans", -15)).pack(side="left", padx=12)
        self.play_button = ttk.Button(bottom, text="Play offline", style="Play.TButton", command=self.play)
        self.play_button.pack(side="right")
        ttk.Button(bottom, text="Quit", command=root.destroy).pack(side="right", padx=12)
        self.status = tk.StringVar(value="The countryside and saved districts need no internet. F2 returns here.")
        ttk.Label(frame, textvariable=self.status, style="Muted.TLabel", wraplength=780).pack(anchor="w", pady=(15, 10))
        ttk.Label(frame, text=ATTRIBUTION, style="Muted.TLabel", wraplength=780).pack(anchor="w")
        ttk.Label(frame, text="Real streets and footprints. Estimated heights, artistic windows and simulated traffic.", style="Muted.TLabel", wraplength=780).pack(anchor="w", pady=(4, 0))
        self.populate([])
        self.entry.focus_set()
        root.after(100, self.receive)

    def populate(self, results):
        self.table.delete(*self.table.get_children())
        self.rows.clear()
        cities = [{"name": "The Countryside", "country": True}]
        cities += saved_cities(self.cache)
        cities += [{"name": "Procedural city", "procedural": True}]
        existing = {(c.get("latitude"), c.get("longitude")) for c in cities if "latitude" in c}
        cities += [c for c in results + PRESETS if (c["latitude"], c["longitude"]) not in existing]
        seen = set()
        for city in cities:
            key = (city["name"], city.get("latitude"), city.get("longitude"))
            if key in seen:
                continue
            seen.add(key)
            ready = city.get("path") or city.get("procedural") or city.get("country")
            row = self.table.insert("", "end", values=(city["name"], "Ready offline" if ready else "Download district"))
            self.rows[row] = city
        first = self.table.get_children()[0]
        self.table.selection_set(first)
        self.select()

    def select(self):
        selected = self.table.selection()
        if selected:
            city = self.rows[selected[0]]
            ready = city.get("path") or city.get("procedural") or city.get("country")
            self.play_button.configure(text="Play offline" if ready else "Download & play")

    def work(self, action, done):
        if self.busy:
            return
        self.busy = True
        for button in (self.search_button, self.play_button):
            button.configure(state="disabled")

        def run():
            try:
                self.events.put((done, action()))
            except Exception as error:
                self.events.put(("error", str(error)))
        threading.Thread(target=run, daemon=True).start()

    def find(self):
        if self.busy:
            return
        query = self.query.get()
        self.status.set("Finding matching cities…")
        self.work(lambda: search(query, self.cache), "results")

    def play(self):
        if self.busy:
            return
        selected = self.table.selection()
        if not selected:
            return
        city = self.rows[selected[0]]

        def prepare():
            ready = city if city.get("path") or city.get("procedural") or city.get("country") else \
                download(city, self.cache, lambda message: self.events.put(("progress", message)))
            self.events.put(("progress", "Tuning local radio…"))
            return {**ready, "radio": radio_stations(ready, self.cache)}
        self.status.set("Preparing your district…")
        self.work(prepare, "ready")

    def launch(self, city):
        if not self.binary.is_file():
            self.status.set(f"Game binary missing: {self.binary}. Build it with make build/oop-test.")
            return
        hours = {"Day · 12:00": 12, "Dusk · 17:30": 17.5, "Night · 22:00": 22}[self.time.get()]
        self.cache.mkdir(parents=True, exist_ok=True)
        self.log = (self.cache / "game.log").open("w")
        home = None
        if city.get("country"):
            try:   # the player's own house, from ~/.config/outonparole (never from the repository)
                importlib.reload(home_config)   # the picker stays open between games: pick up a changed compiler
                house = home_config.compile_to(self.cache / "home.txt")
                for warning in house.warnings:
                    self.log.write(f"home config: {warning}\n")
                home = self.cache / "home.txt"
            except FileNotFoundError:
                home = None
            except (home_config.ConfigError, ValueError, KeyError, OSError) as error:
                self.log.write(f"home config: {error}\n")
                self.status.set(f"Your home config has a problem, so the stock farmhouse is used: {error}")
                home = None
        try:
            rate = 0 if self.clock.get() == "Frozen" else float(self.clock.get().rstrip("x"))
            self.game = subprocess.Popen(game_command(self.binary, city, hours, self.weather.get().lower(), rate,
                                                     self.explore.get() == "Drone", self.view.get().lower(), self.driving.get().lower(),
                                                     city.get("radio"), self.steer.get().lower(), home),
                                         cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT)
        except OSError as error:
            self.log.close()
            self.status.set(str(error))
            return
        self.root.withdraw()
        self.root.after(300, self.watch_game)

    def watch_game(self):
        code = self.game.poll()
        if code is None:
            self.root.after(300, self.watch_game)
            return
        self.log.close()
        if code == 20:
            self.root.destroy()
            return
        self.root.deiconify()
        self.populate([])
        self.status.set("Pick another city, or return to your saved district." if code == 0 else f"The game could not open this district. Details: {self.cache / 'game.log'}")

    def receive(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                self.status.set(value)
                continue
            self.busy = False
            for button in (self.search_button, self.play_button):
                button.configure(state="normal")
            if kind == "results":
                self.populate(value)
                if value:
                    # Select the first actual search match, including a saved match.
                    match = next((row for row, city in self.rows.items() if city.get("latitude") == value[0]["latitude"] and city.get("longitude") == value[0]["longitude"]), None)
                    if match:
                        self.table.selection_set(match)
                        self.table.see(match)
                self.status.set("Select a matching city to download its central district." if value else "No matching city. Try a country name too, or use coordinates.")
            elif kind == "ready":
                self.populate([])
                self.launch(value)
            else:
                self.status.set(value)
        self.root.after(100, self.receive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "build/oop-test")
    parser.add_argument("--library", type=Path, default=library_path())
    args = parser.parse_args()
    root = tk.Tk()
    CityPicker(root, args.binary.resolve(), args.library.resolve())
    root.mainloop()


if __name__ == "__main__":
    main()
