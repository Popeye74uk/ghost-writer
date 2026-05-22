import keyboard
import pyperclip
import time
import requests
import json
import os
import sys
import threading
import winreg
from typing import Optional, Dict, Any, List
from dotenv import load_dotenv
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item
import tkinter as tk
from tkinter import ttk

# Load environment variables
load_dotenv()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# App Constants
APP_NAME = "Ghost Writer"
REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(SCRIPT_DIR, "settings.json")
API_URL = "https://openrouter.ai/api/v1/chat/completions"

class GhostWriterApp:
    """
    Main application class for Ghost Writer.
    Handles system tray icon, hotkeys, AI processing, and the Scratchpad UI.
    """
    def __init__(self):
        self.icon: Optional[pystray.Icon] = None
        self.running: bool = True
        self.processing: bool = False
        self.scratchpad_open: bool = False
        
        # Load user settings or defaults
        self.settings = self.load_settings()
        self.current_mode = self.settings.get("last_mode", "Polish")
        self.notifications_enabled = self.settings.get("notifications_enabled", True)
        
        # AI Personas / Instructions
        self.modes = {
            "Spelling & Grammar": "Correct ONLY spelling and grammar errors. Do NOT change the tone, style, or flow of the text. Return ONLY the corrected text.",
            "Polish": "Fix grammar and flow. Return ONLY the polished text.",
            "Professional": "Make this text sound professional and business-ready. Return ONLY the result.",
            "Casual": "Make this text sound friendly and casual. Return ONLY the result.",
            "De-Sass": "Translate this frustrated/angry message into polite, professional corporate language. Return ONLY the result.",
            "ELI5": "Explain this complex text like I am five years old. Use simple words. Return ONLY the result.",
            "Refactor Code": "Analyze and improve this code for readability and efficiency. Add concise comments. Return ONLY the improved code block.",
            "Summarize": "Summarize this text into 1-2 concise sentences. Return ONLY the result.",
            "Prompt Engineer": "You are an expert prompt engineer. Your ONLY task is to rewrite and optimize the user's text into a highly effective prompt for another AI. Do NOT answer the prompt itself. Return ONLY the improved prompt text."
        }

    def load_settings(self) -> Dict[str, Any]:
        """Loads app settings from a local JSON file."""
        try:
            if os.path.exists(SETTINGS_PATH):
                with open(SETTINGS_PATH, "r") as f:
                    return json.load(f)
        except Exception as e:
            print(f"Error loading settings: {e}")
        return {"primary_model": "openrouter/auto", "last_mode": "Polish", "notifications_enabled": True}

    def save_settings(self):
        """Saves current state and user preferences to local storage."""
        try:
            self.settings["last_mode"] = self.current_mode
            self.settings["notifications_enabled"] = self.notifications_enabled
            with open(SETTINGS_PATH, "w") as f:
                json.dump(self.settings, f, indent=4)
        except Exception as e:
            print(f"Error saving settings: {e}")

    def create_icon_image(self) -> Image.Image:
        """Generates a simple stylized 'G' icon for the system tray."""
        width, height = 64, 64
        image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        dc = ImageDraw.Draw(image)
        # Background Circle
        dc.ellipse([2, 2, 62, 62], fill=(20, 20, 25), outline=(0, 255, 255), width=3)
        # Ghostly 'G' shape
        dc.arc([15, 15, 49, 49], start=45, end=315, fill=(0, 255, 255), width=5)
        dc.line([32, 32, 49, 32], fill=(0, 255, 255), width=5)
        return image

    def is_autostart_enabled(self) -> bool:
        """Checks if the app is registered in Windows Startup."""
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_READ)
            winreg.QueryValueEx(key, APP_NAME)
            winreg.CloseKey(key)
            return True
        except: return False

    def toggle_autostart(self, icon: pystray.Icon, item: pystray.MenuItem):
        """Adds or removes the app from Windows Startup registry."""
        state = not item.checked
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_WRITE)
            if state:
                # Add registry entry
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" "{os.path.abspath(__file__)}"')
            else:
                # Remove registry entry
                try: winreg.DeleteValue(key, APP_NAME)
                except: pass
            winreg.CloseKey(key)
        except Exception as e:
            self.notify(f"Autostart Error: {e}")

    def toggle_notifications(self, icon: pystray.Icon, item: pystray.MenuItem):
        """Toggles whether system notifications are shown."""
        self.notifications_enabled = not self.notifications_enabled
        self.save_settings()
        if self.notifications_enabled:
            self.notify("Notifications enabled.")

    def set_mode(self, mode: str):
        """Closure to create a menu handler for setting AI modes."""
        def inner(icon, item):
            self.current_mode = mode
            self.save_settings()
            self.notify(f"Mode set to: {mode}")
        return inner

    def is_mode_selected(self, mode: str):
        """Helper to check if a mode is currently active in the menu."""
        return lambda item: self.current_mode == mode

    def get_selected_text(self) -> Optional[str]:
        """
        Attempts to grab selected text via clipboard simulation.
        Falls back to 'Select All' (Ctrl+A) if nothing is highlighted.
        """
        original_clipboard = pyperclip.paste()
        pyperclip.copy("")  # Clear clipboard to detect new content
        time.sleep(0.1)
        
        # Step 1: Try copying selection
        keyboard.press_and_release('ctrl+c')
        for _ in range(10):
            time.sleep(0.1)
            text = pyperclip.paste()
            if text and text.strip(): return text
            
        # Step 2: Fallback to Select All
        keyboard.press_and_release('ctrl+a')
        time.sleep(0.1)
        keyboard.press_and_release('ctrl+c')
        
        for _ in range(10):
            time.sleep(0.1)
            text = pyperclip.paste()
            if text and text.strip(): return text
            
        # Cleanup: Restore original clipboard if no text found anywhere
        if original_clipboard:
            pyperclip.copy(original_clipboard)
        return None

    def _prepare_api_request(self, text: str, instruction: str, stream: bool = False) -> tuple:
        """Internal helper to prepare headers and payload for the OpenRouter API."""
        headers = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "HTTP-Referer": "https://github.com/gemini-cli/ghost-writer",
            "X-OpenRouter-Title": "Ghost Writer",
            "Content-Type": "application/json"
        }
        
        # Reload model setting from disk in case it was changed
        model = self.load_settings().get("primary_model", "openrouter/auto")
        
        # Enforce strict zero-chatter output
        strict_instruction = instruction + "\n\nCRITICAL RULE: You are an automated text replacement tool. Output ONLY the raw final result. Do NOT include any explanations, greetings, conversational filler, or markdown formatting blocks (like ```). Just the raw text."
        
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": strict_instruction},
                {"role": "user", "content": text}
            ],
            "stream": stream,
            "temperature": 0.3
        }
        return headers, payload

    def stream_and_type(self, text: str, instruction: str):
        """
        Calls the AI API and 'types' the response directly into the active window.
        Uses streaming for a responsive experience.
        """
        if not OPENROUTER_API_KEY:
            self.notify("Error: No API Key found in .env", force=True)
            return

        headers, payload = self._prepare_api_request(text, instruction, stream=True)

        try:
            response = requests.post(API_URL, headers=headers, data=json.dumps(payload), stream=True, timeout=15)

            if response.status_code != 200:
                try: error_msg = response.json().get('error', {}).get('message', 'Unknown Error')
                except: error_msg = f"HTTP {response.status_code}"
                self.notify(f"API Error: {error_msg}", force=True)
                return

            # Clear the old text in the app
            keyboard.press_and_release('backspace')
            time.sleep(0.05)

            # Process stream and type content character-by-character (simulated)
            full_response = []
            for line in response.iter_lines():
                if line:
                    decoded_line = line.decode('utf-8')
                    if decoded_line.startswith('data: '):
                        data_str = decoded_line[6:]
                        if data_str == '[DONE]': break
                        try:
                            data = json.loads(data_str)
                            content = data['choices'][0]['delta'].get('content', '')
                            if content:
                                keyboard.write(content)
                                full_response.append(content)
                        except: continue
            
            # Copy the generated response to the clipboard for the user
            final_text = "".join(full_response)
            if final_text:
                pyperclip.copy(final_text)
            
        except Exception as e:
            self.notify(f"Connection Error: {str(e)}", force=True)

    def call_api_direct(self, text: str, instruction: str) -> Optional[str]:
        """
        Non-streaming API call used primarily for the Scratchpad window.
        Returns the full text result as a string.
        """
        if not OPENROUTER_API_KEY:
            self.notify("Error: No API Key", force=True)
            return None

        headers, payload = self._prepare_api_request(text, instruction, stream=False)

        try:
            response = requests.post(API_URL, headers=headers, data=json.dumps(payload), timeout=20)
            if response.status_code == 200:
                return response.json()['choices'][0]['message']['content']
            else:
                try: error_msg = response.json().get('error', {}).get('message', 'Unknown Error')
                except: error_msg = f"HTTP {response.status_code}"
                self.notify(f"API Error: {error_msg}", force=True)
                return None
        except Exception as e:
            self.notify(f"Connection Error: {str(e)}", force=True)
            return None

    def notify(self, message: str, force: bool = False):
        """Displays a Windows system notification if enabled."""
        if self.icon and (self.notifications_enabled or force):
            # Truncate to stay within Windows notification limits
            safe_message = (message[:250] + "...") if len(message) > 250 else message
            self.icon.notify(safe_message, APP_NAME)

    def on_trigger_style(self):
        """Handler for Ctrl+F10 Hotkey: Uses currently selected tray style."""
        if self.processing: return
        self.processing = True
        try:
            text = self.get_selected_text()
            if text:
                preview = (text[:20] + '...') if len(text) > 20 else text
                self.notify(f"[{self.current_mode}] Processing: \"{preview}\"")
                self.stream_and_type(text, self.modes[self.current_mode])
            else:
                self.notify("No text found. Highlight some text first.")
        finally:
            self.processing = False

    def on_trigger_spelling(self):
        """Handler for Ctrl+F9 Hotkey: Always triggers Spelling & Grammar."""
        if self.processing: return
        self.processing = True
        try:
            text = self.get_selected_text()
            if text:
                preview = (text[:20] + '...') if len(text) > 20 else text
                self.notify(f"[Spelling] Processing: \"{preview}\"")
                self.stream_and_type(text, self.modes["Spelling & Grammar"])
            else:
                self.notify("No text found. Highlight some text first.")
        finally:
            self.processing = False

    def open_scratchpad(self):
        """Handler for Ctrl+F11 Hotkey: Launches the singleton Scratchpad GUI."""
        if self.scratchpad_open:
            return 
        self.scratchpad_open = True
        threading.Thread(target=self._run_scratchpad_gui, daemon=True).start()

    def _run_scratchpad_gui(self):
        """Constructs and manages the Tkinter Scratchpad window."""
        root = tk.Tk()
        root.title(f"{APP_NAME} - Scratchpad")
        
        # Geometry: Center window and take 80% width / 60% height
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = int(sw * 0.8), int(sh * 0.6)
        x, y = (sw - w) // 2, (sh - h) // 2
        root.geometry(f"{w}x{h}+{x}+{y}")
        
        # Bypass Windows background focus prevention by simulating an Alt key press
        keyboard.press_and_release('alt')
        
        # Force window to foreground reliably on Windows
        root.deiconify()
        root.attributes('-topmost', True)
        root.update()
        root.attributes('-topmost', False)
        root.lift()
        root.focus_force()

        # UI Layout: Buttons on bottom, Text area fills the rest
        btn_frame = ttk.Frame(root)
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0, 10))

        text_area = tk.Text(root, wrap=tk.WORD, font=("Segoe UI", 11), undo=True)
        text_area.pack(side=tk.TOP, expand=True, fill=tk.BOTH, padx=10, pady=10)
        
        # Initial clipboard grab
        try:
            clip_text = root.clipboard_get()
            if clip_text: text_area.insert("1.0", clip_text)
        except: pass
        
        # Focus the text area after the window has fully rendered
        root.after(100, text_area.focus_force)

        def copy_all():
            """Copies all current text in scratchpad to clipboard."""
            content = text_area.get("1.0", tk.END).strip()
            if content:
                pyperclip.copy(content)
                self.notify("Copied to clipboard!")

        def process_scratchpad_task(mode_name: str):
            """Internal handler for AI buttons in the Scratchpad."""
            text = text_area.get("1.0", tk.END).strip()
            if not text: return
            
            # Disable buttons while processing
            for child in btn_frame.winfo_children():
                child.configure(state="disabled")
            root.title(f"Processing ({mode_name})...")
            
            def do_work():
                try:
                    result = self.call_api_direct(text, self.modes[mode_name])
                    if result:
                        pyperclip.copy(result)
                        def update_ui():
                            text_area.delete("1.0", tk.END)
                            text_area.insert("1.0", result)
                            root.title(f"{APP_NAME} - Scratchpad")
                            self.notify(f"[{mode_name}] Result ready and copied!")
                        root.after(0, update_ui)
                finally:
                    # Re-enable buttons
                    root.after(0, lambda: [c.configure(state="normal") for c in btn_frame.winfo_children()])
            
            threading.Thread(target=do_work, daemon=True).start()

        # Build Buttons
        ttk.Button(btn_frame, text="Check Spelling", command=lambda: process_scratchpad_task("Spelling & Grammar")).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text=f"Rewrite ({self.current_mode})", command=lambda: process_scratchpad_task(self.current_mode)).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Prompt Engineer", command=lambda: process_scratchpad_task("Prompt Engineer")).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(btn_frame, text="Copy All", command=copy_all).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="Clear", command=lambda: text_area.delete("1.0", tk.END)).pack(side=tk.RIGHT, padx=5)
        
        root.mainloop()
        self.scratchpad_open = False

    def run_tray(self):
        """Initializes the system tray icon and its context menu."""
        mode_menu = [
            item(m, self.set_mode(m), checked=self.is_mode_selected(m), radio=True)
            for m in self.modes.keys()
        ]
        menu = (
            item(f'{APP_NAME} ({self.current_mode})', lambda: None, enabled=False),
            item('Select Writing Style (Ctrl+F10)', pystray.Menu(*mode_menu)),
            item('Quick Spelling Fix (Ctrl+F9)', lambda: None, enabled=False),
            item('Open Scratchpad (Ctrl+F11)', self.open_scratchpad),
            item('Show Notifications', self.toggle_notifications, checked=lambda item: self.notifications_enabled),
            item('Run at Startup', self.toggle_autostart, checked=lambda item: self.is_autostart_enabled()),
            item('Exit', self.on_exit)
        )
        self.icon = pystray.Icon(APP_NAME, self.create_icon_image(), APP_NAME, menu)
        self.icon.run()

    def on_exit(self, icon: pystray.Icon, item: pystray.MenuItem):
        """Gracefully shuts down the application."""
        self.running = False
        icon.stop()
        os._exit(0)

    def warmup_api(self):
        """Performs a tiny background request to 'warm up' the API connection."""
        def task():
            if OPENROUTER_API_KEY:
                self.call_api_direct("hi", "Say 'Ready'")
        threading.Thread(target=task, daemon=True).start()

    def setup(self):
        """Binds global hotkeys and starts the background tray process."""
        keyboard.add_hotkey('ctrl+f10', self.on_trigger_style)
        keyboard.add_hotkey('ctrl+f9', self.on_trigger_spelling)
        keyboard.add_hotkey('ctrl+f11', self.open_scratchpad)
        self.warmup_api()
        self.run_tray()

if __name__ == "__main__":
    app = GhostWriterApp()
    app.setup()
