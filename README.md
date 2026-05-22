# ✍️ Ghost Writer

A powerful, AI-driven Windows utility that lives in your system tray and helps you refine your text on the fly. Select text anywhere, press a hotkey, and let **Ghost Writer** polish, professionalize, or even "de-sass" your writing using OpenRouter models.

## 🚀 Key Features
- **System Tray Integration**: Runs quietly in the background with a sleek, customizable tray icon.
- **Context-Aware Modes**:
  - **Spelling & Grammar**: Pure correction without changing your voice.
  - **Polish**: Improves flow and grammar.
  - **Professional**: Business-ready tone.
  - **De-Sass**: Translates "spicy" messages into polite corporate-speak.
  - **Refactor Code**: AI-powered code improvement.
  - **Prompt Engineer**: Optimizes your text into a high-quality AI prompt.
  - **And more...** (ELI5, Casual, Summarize).
- **Global Hotkeys**: Trigger AI processing instantly from any application.
- **Scratchpad UI**: A dedicated space for quick text manipulation and review.
- **Auto-Start**: Optional Windows startup integration.

## 🛠️ Tech Stack
- **Language**: Python
- **API**: OpenRouter (supports various LLMs)
- **UI**: Tkinter & PyStray
- **Libraries**: `keyboard`, `pyperclip`, `requests`, `python-dotenv`, `Pillow`.

## 📥 Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/Popeye74uk/ghost-writer.git
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install keyboard pyperclip requests python-dotenv Pillow pystray
   ```
4. Configure your API key:
   - Create a `.env` file in the root directory.
   - Add your key: `OPENROUTER_API_KEY=your_key_here`

## 🎮 How to Use
Run the script using Python:
```bash
python ghost_writer.pyw
```
Use the tray icon to switch modes, open the scratchpad, or configure settings.

## 📜 License
MIT
