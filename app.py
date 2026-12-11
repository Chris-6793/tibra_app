import difflib
import io
import json
import os
import random
import time
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from PIL import Image, ImageDraw
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

try:
    from google import genai
except ImportError:
    genai = None

APP_NAME = "Tibra App"
BASE_DIR = Path(__file__).parent
NOTES_FILE = BASE_DIR / "notes.json"
PROFILE_FILE = BASE_DIR / "profile.json"
OUTPUT_DIR = BASE_DIR / "outputs"

console = Console()

COMMANDS = [
    "status",
    "help",
    "name",
    "note",
    "notes",
    "find",
    "inspire",
    "focus",
    "guess",
    "ask",
    "draw",
    "pdf",
    "speak",
    "open",
    "quit",
]

QUOTES = [
    "Small steps every day beat big plans that never start.",
    "Debugging is just detective work with better error messages.",
    "Ship a simple working version first; polish it into something lovely next.",
    "Curiosity turns 'I don't know' into 'Let's test that in Python.'",
]


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_profile() -> dict:
    profile = load_json(PROFILE_FILE, {"name": "Builder", "xp": 0})
    if "name" not in profile:
        profile["name"] = "Builder"
    if "xp" not in profile:
        profile["xp"] = 0
    return profile


def award_xp(points: int) -> int:
    profile = get_profile()
    profile["xp"] += points
    save_json(PROFILE_FILE, profile)
    return profile["xp"]


def level_from_xp(xp: int) -> str:
    level = (xp // 50) + 1
    return f"Lv.{level}"


def greeting_for_hour(hour: int) -> str:
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def ask_gemini(question: str) -> str:
    if genai is None:
        return '[yellow]google-genai is not installed. Run: pip install --upgrade "google-genai>=2.3.0"[/yellow]'
    if not os.environ.get("GEMINI_API_KEY"):
        return (
            "[yellow]GEMINI_API_KEY is not set yet.[/yellow]\n"
            "Set it in cmd before running Python: [cyan]set GEMINI_API_KEY=your_key_here[/cyan]"
        )

    with Progress(
        SpinnerColumn(),
        TextColumn("[cyan]Tibra AI is thinking...[/cyan]"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("thinking", total=None)
        try:
            client = genai.Client()
            interaction = client.interactions.create(
                model="gemini-3.5-flash-lite",
                input=f"Answer concisely and clearly: {question}",
            )
            progress.update(task, completed=True)
            return interaction.output_text or "(No text returned)"
        except Exception as exc:
            return f"[red]AI request failed:[/red] {exc}"


def _save_local_fallback_image(prompt: str, filename: Path) -> None:
    # Build on a smaller pixel grid (160x90) and scale up 4x with NEAREST for crisp pixel art
    pw, ph = 160, 90
    pixel_img = Image.new("RGB", (pw, ph), color=(22, 27, 46))
    pdraw = ImageDraw.Draw(pixel_img)

    # Cozy night window & stars
    pdraw.rectangle([16, 10, 52, 42], fill=(14, 18, 34), outline=(99, 179, 237))
    pdraw.line([(34, 10), (34, 42)], fill=(99, 179, 237), width=1)
    pdraw.line([(16, 26), (52, 26)], fill=(99, 179, 237), width=1)
    for sx, sy in [(22, 16), (44, 18), (26, 33), (42, 35)]:
        pdraw.point((sx, sy), fill=(250, 240, 137))

    # Warm glow pool around lamp
    pdraw.ellipse([86, 34, 146, 68], fill=(66, 52, 34))

    # Wooden desk surface
    pdraw.rectangle([0, 60, pw - 1, ph - 1], fill=(101, 67, 33))
    pdraw.line([(0, 60), (pw - 1, 60)], fill=(156, 108, 58), width=1)
    for dy in range(66, ph, 6):
        pdraw.line([(0, dy), (pw - 1, dy)], fill=(78, 50, 24), width=1)

    # Pixel-art desk lamp (base, arm, shade, warm bulb)
    pdraw.rectangle([104, 56, 128, 60], fill=(74, 85, 104))
    pdraw.rectangle([114, 34, 118, 56], fill=(113, 128, 150))
    pdraw.polygon([(102, 34), (130, 34), (124, 22), (108, 22)], fill=(237, 137, 54))
    pdraw.rectangle([111, 34, 121, 37], fill=(254, 240, 138))

    # Little notebook/mug on desk
    pdraw.rectangle([30, 51, 44, 60], fill=(237, 242, 247))
    pdraw.line([(33, 54), (41, 54)], fill=(66, 153, 225), width=1)
    pdraw.line([(33, 57), (39, 57)], fill=(66, 153, 225), width=1)

    img = pixel_img.resize((640, 360), resample=Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)

    # Caption bar at top
    draw.rectangle([0, 0, 640, 28], fill=(15, 23, 42))
    short_prompt = prompt[:68] + ("..." if len(prompt) > 68 else "")
    draw.text((10, 7), f"TIBRA PIXEL STUDIO: {short_prompt}", fill=(247, 250, 252))
    img.save(filename)


def generate_image_file(prompt: str) -> str:
    if genai is None:
        return '[yellow]google-genai is not installed. Run: pip install --upgrade "google-genai>=2.3.0"[/yellow]'
    if not os.environ.get("GEMINI_API_KEY"):
        return (
            "[yellow]GEMINI_API_KEY is not set yet.[/yellow]\n"
            "Set it in cmd before running Python: [cyan]set GEMINI_API_KEY=your_key_here[/cyan]"
        )

    OUTPUT_DIR.mkdir(exist_ok=True)
    filename = OUTPUT_DIR / f"tibra_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"

    with Progress(
        SpinnerColumn(),
        TextColumn("[magenta]Creating image...[/magenta]"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("drawing", total=None)
        try:
            client = genai.Client()
            response = client.models.generate_content(
                model="gemini-3.1-flash-lite-image",
                contents=prompt,
            )
            candidates = getattr(response, "candidates", None) or []
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        image = Image.open(io.BytesIO(inline.data))
                        image.save(filename)
                        progress.update(task, completed=True)
                        xp = award_xp(15)
                        return (
                            f"[bold green]Saved image (+15 XP):[/bold green] [cyan]{filename}[/cyan]\n"
                            f"Total: {xp} XP ({level_from_xp(xp)})"
                        )
            _save_local_fallback_image(prompt, filename)
            progress.update(task, completed=True)
            xp = award_xp(5)
            return (
                f"[bold yellow]No image returned — saved local fallback (+5 XP):[/bold yellow] [cyan]{filename}[/cyan]\n"
                f"Total: {xp} XP ({level_from_xp(xp)})"
            )
        except Exception as exc:
            err_text = str(exc)
            if "429" in err_text or "RESOURCE_EXHAUSTED" in err_text:
                _save_local_fallback_image(prompt, filename)
                progress.update(task, completed=True)
                xp = award_xp(5)
                return (
                    f"[bold yellow]Quota hit — saved local fallback image (+5 XP):[/bold yellow] [cyan]{filename}[/cyan]\n"
                    f"Total: {xp} XP ({level_from_xp(xp)})"
                )
            return f"[red]Image generation failed:[/red] {exc}"


def create_text_pdf(text: str) -> str:
    OUTPUT_DIR.mkdir(exist_ok=True)
    pdf_path = OUTPUT_DIR / f"tibra_note_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    try:
        safe_text = text.encode("latin-1", errors="replace").decode("latin-1")
        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 8, txt=safe_text)
        pdf.output(str(pdf_path))
        xp = award_xp(10)
        return (
            f"[bold green]Created PDF (+10 XP):[/bold green] [cyan]{pdf_path}[/cyan]\n"
            f"Total: {xp} XP ({level_from_xp(xp)})"
        )
    except Exception as exc:
        return f"[red]PDF creation failed:[/red] {exc}"


def speak_text(text: str) -> str:
    if pyttsx3 is None:
        return "[yellow]pyttsx3 is not installed. Run: pip install pyttsx3[/yellow]"
    try:
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
        engine.stop()
        xp = award_xp(5)
        return f"[bold green]Spoken aloud (+5 XP)[/bold green] • Total: {xp} XP ({level_from_xp(xp)})"
    except Exception as exc:
        return f"[red]Speech failed:[/red] {exc}"


def open_latest_output() -> str:
    if not OUTPUT_DIR.exists():
        return "[yellow]No outputs folder found yet. Run 'draw' or 'pdf' first.[/yellow]"

    files = [
        p for p in OUTPUT_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".png", ".pdf"}
    ]
    if not files:
        return "[yellow]No generated PNG or PDF files found in outputs.[/yellow]"

    latest = max(files, key=lambda p: p.stat().st_mtime)
    try:
        os.startfile(latest)
        return f"[bold green]Opened latest file:[/bold green] [cyan]{latest.name}[/cyan]"
    except Exception as exc:
        return f"[red]Could not open '{latest.name}':[/red] {exc}"


def run_focus_timer(seconds: int) -> None:
    seconds = max(3, min(seconds, 3600))
    console.print(f"[bold cyan]Starting {seconds}s focus session...[/bold cyan]")
    with Progress(
        SpinnerColumn(),
        TextColumn("[green]Focusing...[/green]"),
        TextColumn("[bold]{task.completed}/{task.total}s[/bold]"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("focus", total=seconds)
        for _ in range(seconds):
            time.sleep(1)
            progress.advance(task, 1)
    xp = award_xp(15)
    console.print(f"[bold green]Focus complete! +15 XP[/bold green] (Total: {xp} XP, {level_from_xp(xp)})")


def run_guess_game() -> None:
    secret = random.randint(1, 20)
    console.print("[bold magenta]Number Guess![/bold magenta] Pick a number from 1 to 20 (5 tries).")
    for attempt in range(1, 6):
        guess_raw = input(f"Guess #{attempt}: ").strip()
        if not guess_raw.isdigit():
            console.print("[yellow]Enter a whole number between 1 and 20.[/yellow]")
            continue
        guess = int(guess_raw)
        if guess == secret:
            xp = award_xp(20)
            console.print(f"[bold green]Spot on in {attempt} tries! +20 XP[/bold green] (Total: {xp} XP, {level_from_xp(xp)})")
            return
        hint = "Too low!" if guess < secret else "Too high!"
        console.print(f"[cyan]{hint}[/cyan]")
    console.print(f"[yellow]Out of tries! The number was {secret}.[/yellow]")


def show_notes(filter_text: str = "") -> None:
    notes = load_json(NOTES_FILE, [])
    if filter_text:
        matches = [(i + 1, n) for i, n in enumerate(notes) if filter_text.lower() in n.lower()]
        title = f"Notes matching '{filter_text}'"
    else:
        matches = [(i + 1, n) for i, n in enumerate(notes)]
        title = "Saved Notes"

    if not matches:
        console.print("[yellow]No matching notes found.[/yellow]")
        return

    table = Table(title=title, border_style="cyan")
    table.add_column("#", style="bold cyan", width=4)
    table.add_column("Note", style="white")
    for idx, text in matches:
        table.add_row(str(idx), text)
    console.print(table)


def show_help() -> None:
    table = Table(title="Tibra App Commands", border_style="green")
    table.add_column("Command", style="bold cyan")
    table.add_column("What it does", style="white")
    rows = [
        ("status", "Show app health, XP, and level"),
        ("name <nickname>", "Save your nickname"),
        ("note <text>", "Save a note (+5 XP)"),
        ("notes", "List all saved notes in a table"),
        ("find <word>", "Search saved notes"),
        ("inspire", "Show a random motivational quote"),
        ("focus <seconds>", "Run a countdown timer (+15 XP)"),
        ("guess", "Play a 1-20 guessing mini-game (+20 XP)"),
        ("ask <question>", "Chat with Gemini AI"),
        ("draw <prompt>", "Generate a PNG image or local fallback (+15 / +5 XP)"),
        ("pdf <text>", "Convert text to a PDF file (+10 XP)"),
        ("speak <text>", "Speak text out loud (+5 XP)"),
        ("open", "Open latest generated PNG or PDF in Windows"),
        ("quit", "Exit Tibra App"),
    ]
    for cmd, desc in rows:
        table.add_row(cmd, desc)
    console.print(table)


def handle_command(line: str) -> bool:
    raw = line.strip()
    if not raw:
        return True

    parts = raw.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in {"quit", "exit"}:
        profile = get_profile()
        console.print(
            f"[bold magenta]Goodbye, {profile['name']}![/bold magenta] "
            f"({profile['xp']} XP • {level_from_xp(profile['xp'])})"
        )
        return False

    if cmd in {"status", "ping"}:
        profile = get_profile()
        console.print(
            f"[bold green]{APP_NAME} online[/bold green] — "
            f"User: [cyan]{profile['name']}[/cyan] | "
            f"XP: [yellow]{profile['xp']}[/yellow] ({level_from_xp(profile['xp'])})"
        )
        return True

    if cmd == "help":
        show_help()
        return True

    if cmd == "name":
        if not arg:
            console.print("[yellow]Usage: name <your nickname>[/yellow]")
            return True
        profile = get_profile()
        profile["name"] = arg
        save_json(PROFILE_FILE, profile)
        console.print(f"[bold green]Nice to meet you, {arg}![/bold green]")
        return True

    if cmd == "note":
        if not arg:
            console.print("[yellow]Usage: note <your note text>[/yellow]")
            return True
        notes = load_json(NOTES_FILE, [])
        notes.append(arg)
        save_json(NOTES_FILE, notes)
        xp = award_xp(5)
        console.print(f"[green]Saved note #{len(notes)} (+5 XP)[/green] • Total: {xp} XP")
        return True

    if cmd == "notes":
        show_notes()
        return True

    if cmd == "find":
        if not arg:
            console.print("[yellow]Usage: find <keyword>[/yellow]")
            return True
        show_notes(arg)
        return True

    if cmd == "inspire":
        console.print(Panel(random.choice(QUOTES), title="Daily Spark", border_style="magenta"))
        return True

    if cmd == "focus":
        seconds = int(arg) if arg.isdigit() else 10
        run_focus_timer(seconds)
        return True

    if cmd == "guess":
        run_guess_game()
        return True

    if cmd == "ask":
        if not arg:
            console.print("[yellow]Usage: ask <your question>[/yellow]")
            return True
        answer = ask_gemini(arg)
        console.print(Panel(answer, title="Tibra AI", border_style="blue"))
        return True

    if cmd == "draw":
        if not arg:
            console.print("[yellow]Usage: draw <image description>[/yellow]")
            return True
        result = generate_image_file(arg)
        console.print(Panel(result, title="Tibra Studio", border_style="magenta"))
        return True

    if cmd == "pdf":
        if not arg:
            console.print("[yellow]Usage: pdf <text to save as PDF>[/yellow]")
            return True
        result = create_text_pdf(arg)
        console.print(Panel(result, title="Tibra PDF", border_style="green"))
        return True

    if cmd == "speak":
        if not arg:
            console.print("[yellow]Usage: speak <text to read aloud>[/yellow]")
            return True
        result = speak_text(arg)
        console.print(Panel(result, title="Tibra Voice", border_style="cyan"))
        return True

    if cmd == "open":
        result = open_latest_output()
        console.print(Panel(result, title="Tibra Viewer", border_style="cyan"))
        return True

    suggestion = difflib.get_close_matches(cmd, COMMANDS, n=1, cutoff=0.6)
    hint = f" Did you mean '[bold cyan]{suggestion[0]}[/bold cyan]'?" if suggestion else ""
    console.print(f"[red]Unknown command '{cmd}'.[/red]{hint} Type '[bold]help[/bold]' to see commands.")
    return True


def main() -> None:
    profile = get_profile()
    greet = greeting_for_hour(datetime.now().hour)
    console.print(
        Panel(
            f"{greet}, [bold cyan]{profile['name']}[/bold cyan]! "
            f"([yellow]{profile['xp']} XP[/yellow] • {level_from_xp(profile['xp'])})\n"
            "Type [bold green]help[/bold green] for commands or [bold red]quit[/bold red] to exit.",
            title=f"[bold magenta]{APP_NAME}[/bold magenta]",
            border_style="bright_blue",
        )
    )
    while True:
        try:
            user_input = input("\ntibra> ")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[bold magenta]Closing Tibra App. Bye![/bold magenta]")
            break
        if not handle_command(user_input):
            break


if __name__ == "__main__":
    main()