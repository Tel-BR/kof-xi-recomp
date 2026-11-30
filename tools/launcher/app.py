"""The launcher window (tkinter, standard library only). Windows is the target platform.

Run from the repo root:  python -m tools.launcher   (or run_launcher.bat)
"""

import argparse
import sys
from pathlib import Path

from . import controls
from .runtime import locate_runtime
from .state import LauncherState

RED, GREEN, GREY, YELLOW = "#c0392b", "#1e8449", "#666666", "#9a6700"


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="launcher", description="KOF XI launcher: keyboard settings and start.")
    parser.add_argument("--runtime-dir", type=Path, help="folder with ps2EntryRunner.exe and its game.ini")
    parser.add_argument("--keep-open", action="store_true", help="do not close the launcher after starting the game")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    import tkinter as tk
    from tkinter import ttk

    launcher_dir = Path(__file__).resolve().parent
    found = locate_runtime(launcher_dir, args.runtime_dir)
    state = LauncherState(found.layout, found.error, args.keep_open)

    root = tk.Tk()
    root.title("KOF XI - Launcher")
    root.minsize(640, 0)
    frame = ttk.Frame(root, padding=14)
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text="The King of Fighters XI", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    path_label = ttk.Label(frame, foreground=GREY)
    path_label.pack(anchor="w", pady=(0, 8))
    issues_label = tk.Label(frame, justify="left", anchor="w", wraplength=600)
    issues_label.pack(fill="x")

    table = ttk.Frame(frame)
    table.pack(fill="x", pady=6)
    slot_buttons, clear_buttons = {}, {}
    hint = ttk.Label(frame, text="Teclado, Jogador 1: até 2 teclas por botão. Clique numa tecla e aperte a nova; Esc cancela.")

    problems_label = tk.Label(frame, justify="left", anchor="w", fg=RED, wraplength=600)
    buttons = ttk.Frame(frame)
    status_label = tk.Label(frame, justify="left", anchor="w", wraplength=600)

    def close():
        root.destroy()

    def on_slot(key, slot):
        state.begin_capture(key, slot)
        root.focus_set()  # so Space/Enter do not press a button while a key is being captured
        refresh()

    def on_clear(key, slot):
        state.clear_slot(key, slot)
        refresh()

    def on_key(event):
        if state.capture is None:
            return None
        if event.keysym == "Escape":
            state.cancel_capture()
        else:
            state.press(controls.glfw_from_windows_key(event.keycode, event.keysym))
        refresh()
        return "break"

    def on_restore():
        state.restore_defaults()
        refresh()

    def on_save():
        state.save()
        refresh()

    def on_play():
        if state.play():
            close()
        else:
            refresh()

    root.bind("<KeyPress>", on_key)

    if state.layout is None:
        tk.Label(frame, text="Não dá para abrir o jogo agora.", fg=RED, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(frame, text=state.locate_error, justify="left", anchor="w", wraplength=600).pack(fill="x", pady=6)
        row = ttk.Frame(frame)
        row.pack(anchor="w")
        ttk.Button(row, text="Sair", command=close).pack(side="left")
        root.mainloop()
        return 0

    for r, (key, label) in enumerate(controls.ACTIONS):
        ttk.Label(table, text=label, width=14).grid(row=r, column=0, sticky="w", pady=1)
        for slot in (0, 1):
            cell = ttk.Frame(table)
            cell.grid(row=r, column=1 + slot, padx=4, sticky="w")
            b = ttk.Button(cell, width=20, command=lambda k=key, s=slot: on_slot(k, s))
            b.pack(side="left")
            x = ttk.Button(cell, text="x", width=2, command=lambda k=key, s=slot: on_clear(k, s))
            x.pack(side="left", padx=(2, 0))
            slot_buttons[(key, slot)], clear_buttons[(key, slot)] = b, x

    hint.pack(anchor="w")
    problems_label.pack(fill="x", pady=(6, 0))
    buttons.pack(anchor="w", pady=10)
    restore_button = ttk.Button(buttons, text="Restaurar padrão", command=on_restore)
    save_button = ttk.Button(buttons, text="Salvar", command=on_save)
    play_button = ttk.Button(buttons, text="Jogar", command=on_play)
    quit_button = ttk.Button(buttons, text="Sair", command=close)
    for w in (restore_button, save_button, play_button, quit_button):
        w.pack(side="left", padx=(0, 6))
    status_label.pack(fill="x")

    def refresh():
        path_label.config(text=f"Configurações em {state.layout.game_ini}")
        lines = [("- " + i.message) for i in state.load_issues]
        issues_label.config(text="Avisos ao ler o game.ini:\n" + "\n".join(lines) if lines else "",
                            fg=RED if controls.has_errors(state.load_issues) else YELLOW)
        for (key, slot), b in slot_buttons.items():
            codes = state.bindings[key]
            if state.capture == (key, slot):
                b.config(text="Pressione uma tecla...")
            else:
                b.config(text=controls.key_name(codes[slot]) if slot < len(codes) else "-")
            b.state(["!disabled"] if slot <= len(codes) else ["disabled"])
            clear_buttons[(key, slot)].state(["!disabled"] if slot < len(codes) else ["disabled"])
        problems = state.problems()
        problems_label.config(text="\n".join(p.message for p in problems))
        can_go = not problems
        needs_save = state.needs_save()
        save_button.state(["!disabled"] if can_go and needs_save else ["disabled"])
        play_button.state(["!disabled"] if can_go else ["disabled"])
        play_button.config(text="Salvar e jogar" if needs_save else "Jogar")
        status_label.config(text=state.status, fg=RED if state.status_is_error else GREEN)

    refresh()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
