# professional_dengue_app_voiceq.py
# Voice-guided Dengue Triage GUI (Urdu). Asks voice questions, you type answers, then generates PDF + voice summary.
# Dependencies: fpdf, matplotlib, pyttsx3, pillow
# Run: python professional_dengue_app_voiceq.py

import os
import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from fpdf import FPDF
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# TTS
try:
    import pyttsx3
    TTS_AVAILABLE = True
except Exception:
    TTS_AVAILABLE = False

# ---------- core evaluation functions (same logic) ----------
def warn_check(inputs):
    return any([
        inputs.get('mucosal_bleeding'),
        inputs.get('persistent_vomiting'),
        inputs.get('severe_abdominal_pain'),
        inputs.get('difficulty_breathing'),
        inputs.get('dizziness_or_faint')
    ])

def evaluate(inputs):
    score = 0
    reasons = []
    guidance = []
    if warn_check(inputs):
        score += 10
        reasons.append("Warning signs present (bleeding/vomiting/severe pain/respiratory/dizziness) (+10)")
        guidance.append("EMERGENCY: فوراً قریبی ہسپتال/ER جائیں۔")
    if inputs.get('fever'):
        score += 2; reasons.append("بخار (+2)")
    if inputs.get('severe_headache') or inputs.get('retro_orbital_pain'):
        score += 1; reasons.append("شدید سر درد / آنکھوں کے پیچھے درد (+1)")
    if inputs.get('body_ache'):
        score += 1; reasons.append("جسمانی درد (+1)")
    if inputs.get('rash'):
        score += 1; reasons.append("داغ/خارش (+1)")
    if inputs.get('nausea_vomiting'):
        score += 1; reasons.append("متلی/الٹی (+1)")
    if inputs.get('ns1') == 'positive':
        score += 4; reasons.append("NS1 مثبت (ابتدائی انفیکشن) (+4)")
    if inputs.get('igm') == 'positive':
        score += 2; reasons.append("IgM مثبت (قریب کا انفیکشن) (+2)")
    pl = inputs.get('platelet_latest')
    if pl is not None:
        try:
            pl = int(pl)
            if pl < 20000:
                score += 6; reasons.append(f"پلیٹ لیٹس بہت کم ({pl}) (+6)")
            elif pl < 50000:
                score += 4; reasons.append(f"پلیٹ لیٹس بہت کم ({pl}) (+4)")
            elif pl < 100000:
                score += 2; reasons.append(f"پلیٹ لیٹس کم ({pl}) (+2)")
            else:
                reasons.append(f"پلیٹ لیٹس {pl} (معمول)")
        except:
            reasons.append("Platelet value unreadable/ignored.")
    hc = inputs.get('hematocrit_change_pct')
    if hc is not None:
        try:
            hc = int(hc)
            if hc >= 20:
                score += 5; reasons.append(f"Hematocrit میں {hc}% اضافہ (ممکنہ plasma leakage) (+5)")
            elif hc >= 10:
                score += 2; reasons.append(f"Hematocrit میں {hc}% اضافہ (+2)")
        except:
            reasons.append("Hematocrit value unreadable/ignored.")
    days = inputs.get('days_since_onset')
    if days is not None:
        try:
            days = int(days)
            if days <= 7:
                reasons.append("پہلے 7 دن میں: NS1 / PCR زیادہ مفید ہیں؛ IgM عموماً دن 4-5 کے بعد آتا ہے۔")
            else:
                reasons.append("ایک ہفتے کے بعد: IgM زیادہ مفید۔ NS1 حساسیت کم ہو جاتی ہے۔")
        except:
            pass
    if score >= 10:
        probability = "HIGH probability — فوری طبی معائنہ ضروری."
    elif score >= 5:
        probability = "POSSIBLE dengue — لیبارٹری کنفرمیشن اور قریبی طبی نگرانی درکار."
    else:
        probability = "LOW probability — گھر پر نگرانی کریں، اگر علامات بگڑیں تو ڈاکٹر سے رجوع کریں."
    if not warn_check(inputs):
        if probability.startswith("HIGH"):
            guidance.append("کلینک/ER: CBC, NS1/PCR, IgM, LFTs؛ مائع اور طبی نگرانی ممکنہ ضرورت.")
        elif probability.startswith("POSSIBLE"):
            guidance.append("تجویز: NS1 اگر <7 دن، PCR اگر دستیاب، IgM اگر >4 دن؛ پیراسیٹامول بخار کے لیے؛ NSAIDs/aspirin سے پرہیز.")
        else:
            guidance.append("آرام، مائع کی مقدار بڑھائیں، پیراسیٹامول لیں؛ NSAIDs/aspirin منع ہیں; 24-48 گھنٹوں میں دوبارہ جانچ کریں اگر بگڑے.")
    guidance.append("ٹیسٹ: CBC روزانہ اگر ممکن ہو؛ hematocrit دیکھیں؛ LFTs۔")
    guidance.append("نوٹ: Blood/platelet transfusion صرف کلینیکل ارشادات کے مطابق۔")
    return {'score': score, 'reasons': reasons, 'probability': probability, 'guidance': guidance}

# ---------- GUI & Voice Q&A ----------
class DengueApp:
    def __init__(self, root):
        self.root = root
        root.title("Dengue Triage — Voice Q&A (Urdu)")
        self.inputs = {
            'name': tk.StringVar(), 'age': tk.StringVar(), 'location_recent_travel': tk.StringVar(),
            'fever': tk.BooleanVar(), 'days_since_onset': tk.StringVar(), 'severe_headache': tk.BooleanVar(),
            'retro_orbital_pain': tk.BooleanVar(), 'body_ache': tk.BooleanVar(), 'rash': tk.BooleanVar(),
            'nausea_vomiting': tk.BooleanVar(), 'mucosal_bleeding': tk.BooleanVar(), 'persistent_vomiting': tk.BooleanVar(),
            'severe_abdominal_pain': tk.BooleanVar(), 'difficulty_breathing': tk.BooleanVar(), 'dizziness_or_faint': tk.BooleanVar(),
            'platelet_latest': tk.StringVar(), 'hematocrit_change_pct': tk.StringVar(), 'ns1': tk.StringVar(value='unknown'),
            'igm': tk.StringVar(value='unknown'),
        }
        frame = ttk.Frame(root, padding=10); frame.grid(sticky='nsew')
        ttk.Label(frame, text="Voice Q&A dengue triage — click 'Start Voice Q&A' and speak/listen.", wraplength=480).grid(row=0, column=0, columnspan=3, pady=6)
        ttk.Button(frame, text="Start Voice Q&A", command=self.voice_qna).grid(row=1, column=0, padx=6, pady=6)
        ttk.Button(frame, text="Assess now (use fields)", command=self.assess).grid(row=1, column=1, padx=6, pady=6)
        ttk.Button(frame, text="Generate PDF Report", command=self.generate_report).grid(row=1, column=2, padx=6, pady=6)
        self.out_text = tk.Text(frame, height=14, width=80); self.out_text.grid(row=2, column=0, columnspan=3, pady=8)
        ttk.Label(frame, text="(Manual edits) Name:").grid(row=3, column=0, sticky='w')
        ttk.Entry(frame, textvariable=self.inputs['name'], width=20).grid(row=3, column=1, sticky='w')
        ttk.Label(frame, text="Age:").grid(row=3, column=2, sticky='w')
        ttk.Entry(frame, textvariable=self.inputs['age'], width=6).grid(row=3, column=2, sticky='e')

    def speak(self, text):
        if not TTS_AVAILABLE:
            return
        try:
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
        except Exception as e:
            print("TTS error:", e)

    def ask_modal(self, question, default=""):
        if TTS_AVAILABLE:
            self.speak(question)
        answer = simpledialog.askstring("Question", question, initialvalue=default, parent=self.root)
        return answer

    def yn_to_bool(self, text):
        if text is None: return False
        t = text.strip().lower()
        return t.startswith('y') or t in ('yes','haan','ha','1','true')

    def voice_qna(self):
        if not TTS_AVAILABLE:
            messagebox.showinfo("TTS not available", "pyttsx3 not installed or TTS not available on this system.")
        qlist = [
           ("Enter your name", 'name', 'text'),
           ("Enter your age", 'age', 'text'),
           ("Do you have fever? (y/n)", 'fever', 'yn'),
           ("How many days have you had fever or symptoms? (number)", 'days_since_onset', 'text'),
           ("Do you have severe headache? (y/n)", 'severe_headache', 'yn'),
           ("Do you have pain behind the eyes? (y/n)", 'retro_orbital_pain', 'yn'),
           ("Do you have body aches? (y/n)", 'body_ache', 'yn'),
           ("Do you have rash or spots on the body? (y/n)", 'rash', 'yn'),
           ("Are you experiencing nausea or vomiting? (y/n)", 'nausea_vomiting', 'yn'),
           ("Is there bleeding from gums or nose? (y/n)", 'mucosal_bleeding', 'yn'),
           ("Are you vomiting repeatedly? (y/n)", 'persistent_vomiting', 'yn'),
           ("Do you have severe abdominal pain? (y/n)", 'severe_abdominal_pain', 'yn'),
           ("Are you having difficulty breathing? (y/n)", 'difficulty_breathing', 'yn'),
           ("Have you experienced dizziness or fainting? (y/n)", 'dizziness_or_faint', 'yn'),
           ("Enter latest platelet count if known (number), otherwise leave blank", 'platelet_latest', 'text'),
           ("Enter percentage change in hematocrit if known (number), otherwise leave blank", 'hematocrit_change_pct', 'text'),
           ("NS1 result (positive/negative/unknown). Type exactly.", 'ns1', 'text'),
           ("IgM result (positive/negative/unknown). Type exactly.", 'igm', 'text'),
        ]
        for prompt, field, ftype in qlist:
            ans = self.ask_modal(prompt, default=self.inputs.get(field).get() if field in self.inputs else "")
            if ans is None:
                if messagebox.askyesno("Cancel", "Do you want to cancel the voice Q&A?"):
                    return
                else:
                    continue
            if ftype == 'yn':
                self.inputs[field].set(self.yn_to_bool(ans))
            else:
                if field in self.inputs:
                    try:
                        self.inputs[field].set(ans.strip())
                    except:
                        pass
        self.assess()

    def collect_inputs_from_vars(self):
        d = {}
        for k,v in self.inputs.items():
            if isinstance(v, tk.BooleanVar):
                d[k] = v.get()
            else:
                d[k] = v.get().strip()
        try: d['platelet_latest'] = int(d['platelet_latest']) if d['platelet_latest'] else None
        except: d['platelet_latest'] = d.get('platelet_latest')
        try: d['hematocrit_change_pct'] = int(d['hematocrit_change_pct']) if d['hematocrit_change_pct'] else None
        except: d['hematocrit_change_pct'] = d.get('hematocrit_change_pct')
        try: d['days_since_onset'] = int(d['days_since_onset']) if d['days_since_onset'] else None
        except: d['days_since_onset'] = d.get('days_since_onset')
        d['ns1'] = d.get('ns1') if d.get('ns1') in ('positive','negative') else 'unknown'
        d['igm'] = d.get('igm') if d.get('igm') in ('positive','negative') else 'unknown'
        return d

    def assess(self):
        d = self.collect_inputs_from_vars()
        res = evaluate(d)
        self.last_result = {'inputs': d, 'result': res}
        self.out_text.delete('1.0', tk.END)
        self.out_text.insert(tk.END, f"Score: {res['score']}\n")
        self.out_text.insert(tk.END, f"Assessment: {res['probability']}\n\n")
        self.out_text.insert(tk.END, "Reasons:\n")
        for r in res['reasons']:
            self.out_text.insert(tk.END, f" - {r}\n")
        self.out_text.insert(tk.END, "\nGuidance:\n")
        for g in res['guidance']:
            self.out_text.insert(tk.END, f" - {g}\n")
        if warn_check(d):
            messagebox.showwarning("EMERGENCY", "Warning signs detected — فوراً ہسپتال جائیں۔")
        try:
            if TTS_AVAILABLE:
                s = f"Assessment: {res['probability']}. Main reasons: " + ", ".join(res['reasons'][:4])
                self.speak(s)
        except Exception as e:
            print("TTS speak failed:", e)

    def make_platelet_chart(self, days_list, vals_list, out_png):
        try:
            plt.figure(figsize=(6,3))
            plt.plot(days_list, vals_list, marker='o')
            plt.title("Platelet trend")
            plt.xlabel("Days")
            plt.ylabel("Platelets (/µL)")
            plt.grid(True)
            plt.tight_layout()
            plt.savefig(out_png)
            plt.close()
            return True
        except Exception as e:
            print("Chart error:", e)
            return False

    def generate_report(self):
        if not hasattr(self, 'last_result'):
            self.assess()
        d = self.last_result['inputs']; res = self.last_result['result']
        fn = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF file","*.pdf")], initialfile="dengue_report.pdf")
        if not fn: return
        try:
            font_path = "NotoNaskhArabic-Regular.ttf"  # place this TTF in same folder
            pdf = FPDF()
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.add_page()
            if os.path.exists(font_path):
                pdf.add_font('NotoNaskh', '', font_path, uni=True)
                pdf.set_font('NotoNaskh', '', 12)
            else:
                pdf.set_font("Arial", size=12)
            pdf.cell(0, 8, "Dengue Triage Report", ln=True)
            pdf.cell(0, 6, f"Generated: {datetime.datetime.now().isoformat()}", ln=True)
            pdf.ln(4)
            if d.get('name'): pdf.cell(0,6, f"Name: {d.get('name')}", ln=True)
            if d.get('age'): pdf.cell(0,6, f"Age: {d.get('age')}", ln=True)
            pdf.ln(4)
            pdf.cell(0,6, "Inputs:", ln=True)
            for k,v in d.items(): pdf.multi_cell(0,6, f" - {k}: {v}")
            pdf.ln(2)
            pdf.cell(0,6, "Evaluation:", ln=True)
            pdf.multi_cell(0,6, f"Score: {res['score']}")
            pdf.multi_cell(0,6, f"Assessment: {res['probability']}")
            pdf.ln(2)
            pdf.cell(0,6, "Reasons:", ln=True)
            for r in res['reasons']: pdf.multi_cell(0,6, f" - {r}")
            pdf.ln(2)
            pdf.cell(0,6, "Guidance:", ln=True)
            for g in res['guidance']: pdf.multi_cell(0,6, f" - {g}")
            pdf.ln(4)
            pdf.multi_cell(0,6, "Disclaimer: Educational triage tool only. Not a definitive medical diagnosis.")
            pdf.output(fn)
            messagebox.showinfo("Report saved", f"Report saved: {fn}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not create PDF: {e}")

    def voice_summary(self):
        if not hasattr(self, 'last_result'):
            self.assess()
        res = self.last_result['result']
        text_lines = [f"Assessment: {res['probability']}.", "Reasons:"] + res['reasons'][:6] + ["Guidance:"] + res['guidance'][:6]
        text = " ".join(text_lines)
        self.out_text.insert(tk.END, "\n\nVoice summary:\n" + text + "\n")
        if not TTS_AVAILABLE:
            messagebox.showinfo("TTS not available", "pyttsx3 not installed or unavailable.")
            return
        try:
            engine = pyttsx3.init()
            out_audio = "dengue_summary.mp3"
            engine.save_to_file(text, out_audio)
            engine.runAndWait()
            messagebox.showinfo("Voice saved", f"Voice summary saved to: {out_audio}")
        except Exception as e:
            messagebox.showerror("TTS error", f"TTS failed: {e}")

# ---------- run ----------
def main():
    root = tk.Tk()
    DengueApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
