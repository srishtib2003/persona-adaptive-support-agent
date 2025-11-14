# persona_gui_fixed.py
# Improved Persona-Adaptive Desktop GUI (focus + samples + shortcuts)

import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox
import json
from datetime import datetime
import sys
import traceback

# ====== RAG IMPORT ======
from mini_rag import MiniRAG


# ---------- Personas & logic ----------
PERSONAS = {
    "angry": {"prefix": "I'm really sorry you faced this inconvenience.", "suffix": "I will escalate this immediately."},
    "new_user": {"prefix": "No worries — I will walk you through this step by step.", "suffix": "Tell me if you want me to guide you through each step."},
    "expert": {"prefix": "Here is the technical breakdown:", "suffix": "If useful, share logs or exact error messages."},
    "impatient": {"prefix": "Quick fix below:", "suffix": "If it fails, tell me and I'll provide another quick option."},
    "casual": {"prefix": "Hey — I can help with that.", "suffix": "Anything else I can do?"},
    "premium": {"prefix": "As a priority customer, here's what I'll do right away:", "suffix": "I'll follow up until this is fully resolved."}
}

def classify_persona(msg: str) -> str:
    m = msg.lower()
    if any(k in m for k in ["useless", "angry", "frustrat", "fix it now", "not working", "hate"]):
        return "angry"
    if any(k in m for k in ["now", "asap", "immediately", "quick", "hurry"]) and len(m.split()) < 12:
        return "impatient"
    if any(k in m for k in ["how do i", "how to", "help me", "i'm new", "first time", "dont know"]):
        return "new_user"
    if any(k in m for k in ["api", "error", "exception", "stack trace", "sql", "docker", "kubernetes"]):
        return "expert"
    if any(k in m for k in ["premium", "paid", "priority", "enterprise", "platinum"]):
        return "premium"
    return "casual"

def generate_reply(persona: str, msg: str) -> str:
    p = PERSONAS.get(persona, PERSONAS["casual"])
    body = ""
    m = msg.lower()
    if any(k for k in ["password", "login", "sign in"] if k in m):
        body = ("1) Try 'Forgot password' -> follow email link.\n2) Check spam folder.\n3) If issue persists, tell me the exact error text.")
    elif any(k for k in ["refund", "charge", "billing"] if k in m):
        body = ("1) Provide order ID or registered email.\n2) I'll start refund review and update you within 24 hrs.")
    elif any(k for k in ["error", "bug", "not working"] if k in m):
        body = ("1) Describe steps to reproduce.\n2) Share any error messages/screenshots.\n3) Try clearing cache or use incognito.")
    else:
        body = ("Thanks for reaching out. Share steps to reproduce, device, and app/browser version.")
    return f"{p['prefix']}\n\n{body}\n\n{p['suffix']}"


# ---------- GUI ----------
class PersonaApp:
    def __init__(self, root):
        self.root = root
        root.title("Persona-Adaptive Support (Demo)")
        root.geometry("820x620")

        # ====== INIT RAG ======
        self.rag = MiniRAG("sample_kb")  # <-- Loads your refund.txt, billing.txt, password.txt

        # Top frame for settings
        top = ttk.Frame(root, padding=6)
        top.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(top, text="Persona override:").pack(side=tk.LEFT, padx=(2,6))
        self.persona_var = tk.StringVar(value="(auto)")
        persona_options = ["(auto)"] + list(PERSONAS.keys())
        self.persona_cb = ttk.Combobox(top, textvariable=self.persona_var, values=persona_options, width=14, state="readonly")
        self.persona_cb.pack(side=tk.LEFT, padx=(0,10))

        # Sample messages dropdown and button
        ttk.Label(top, text="Sample:").pack(side=tk.LEFT)
        self.sample_var = tk.StringVar(value="Choose...")
        samples = {
            "Angry (fix it now)": "This app is useless, fix it now!",
            "Password help": "How do I reset my password? I can't login.",
            "Billing/refund": "I want a refund for order 12345.",
            "API error": "I'm getting error 500 when calling the API."
        }
        self.samples = samples
        self.sample_cb = ttk.Combobox(top, textvariable=self.sample_var, values=list(samples.keys()), width=28, state="readonly")
        self.sample_cb.pack(side=tk.LEFT, padx=(6,8))
        ttk.Button(top, text="Use sample", command=self.use_sample).pack(side=tk.LEFT)

        ttk.Button(top, text="Save convo", command=self.save_conversation).pack(side=tk.RIGHT, padx=6)
        ttk.Button(top, text="Clear", command=self.clear_conversation).pack(side=tk.RIGHT)

        # Conversation display
        self.chat = scrolledtext.ScrolledText(root, wrap=tk.WORD, state='disabled', font=("Segoe UI", 10))
        self.chat.pack(expand=True, fill=tk.BOTH, padx=8, pady=8)

        # Bottom frame for input
        bottom = ttk.Frame(root, padding=8)
        bottom.pack(side=tk.BOTTOM, fill=tk.X)

        self.input_var = tk.StringVar()
        self.entry = ttk.Entry(bottom, textvariable=self.input_var)
        self.entry.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0,8))
        self.entry.bind("<Return>", self.on_send)          
        self.entry.bind("<Control-s>", lambda e: self.save_conversation())

        send_btn = ttk.Button(bottom, text="Send", command=self.on_send)
        send_btn.pack(side=tk.RIGHT)

        # Status bar
        self.status = tk.StringVar(value="Ready")
        status_bar = ttk.Label(root, textvariable=self.status, anchor="w", relief="sunken")
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # Conversation store
        self.history = []

        # Welcome message
        self._append_agent("Hello! This is a persona-adaptive demo with RAG. Type a message and press Send.")
        self.root.after(100, lambda: self.entry.focus_set())

        # Exception hook
        def handle_exception(exc_type, exc_value, exc_traceback):
            msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_traceback))
            print(msg, file=sys.stderr)
            messagebox.showerror("Error", f"An unexpected error occurred.")
        sys.excepthook = handle_exception


    def on_send(self, event=None):
        try:
            msg = self.input_var.get().strip()
            if not msg:
                self.status.set("Type a message to send.")
                return

            # Persona decision
            override = self.persona_var.get()
            if override != "(auto)":
                persona = override
            else:
                persona = classify_persona(msg)

            # ====== RAG retrieval ======
            filename, kb_text = self.rag.retrieve(msg)
            rag_part = f"\n\n📘 Based on {filename}:\n{kb_text}"

            # Generate persona + KB combined reply
            reply = generate_reply(persona, msg) + rag_part

            # Save to history
            entry = {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "persona": persona,
                "user_message": msg,
                "assistant_reply": reply
            }
            self.history.append(entry)

            # Update UI
            self._append_user(msg, persona)
            self._append_agent(reply)
            self.input_var.set("")
            self.entry.focus_set()
            self.status.set(f"Sent ({persona})")

        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Error", f"Error: {e}")


    def use_sample(self):
        key = self.sample_var.get()
        if key in self.samples:
            self.input_var.set(self.samples[key])
            self.entry.focus_set()

    def _append_user(self, text, persona):
        ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%SZ")
        self.chat.config(state='normal')
        self.chat.insert(tk.END, f"User ({persona}) — {ts}\n")
        self.chat.insert(tk.END, text + "\n\n")
        self.chat.config(state='disabled')
        self.chat.see(tk.END)

    def _append_agent(self, text):
        ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%SZ")
        self.chat.config(state='normal')
        self.chat.insert(tk.END, f"Agent — {ts}\n")
        self.chat.insert(tk.END, text + "\n\n")
        self.chat.config(state='disabled')
        self.chat.see(tk.END)


    def save_conversation(self):
        if not self.history:
            messagebox.showinfo("Save", "No conversation to save.")
            return
        try:
            fpath = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON files","*.json")])
            if not fpath:
                return
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(self.history, f, indent=2)
            messagebox.showinfo("Saved", f"Conversation saved.")
            self.status.set("Saved")
        except Exception as e:
            messagebox.showerror("Save failed", f"Could not save: {e}")


    def clear_conversation(self):
        if messagebox.askyesno("Clear", "Clear the conversation?"):
            self.history = []
            self.chat.config(state='normal')
            self.chat.delete("1.0", tk.END)
            self.chat.config(state='disabled')
            self._append_agent("Conversation cleared. Start a new one!")
            self.status.set("Cleared")


if __name__ == "__main__":
    root = tk.Tk()
    style = ttk.Style()
    try:
        style.theme_use('clam')
    except:
        pass
    app = PersonaApp(root)
    root.mainloop()
