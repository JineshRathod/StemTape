from fpdf import FPDF
from datetime import datetime

class PDF(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 14)
        self.cell(0, 10, 'Music Stem Extractor - Project Summary', 0, 1, 'C')
        self.ln(5)
    
    def footer(self):
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')
    
    def section_title(self, title):
        self.set_font('Arial', 'B', 12)
        self.cell(0, 8, title, 0, 1, 'L')
        self.ln(2)
    
    def body_text(self, text):
        self.set_font('Arial', '', 10)
        self.multi_cell(0, 5, text)
        self.ln(2)
    
    def code_block(self, code):
        self.set_font('Courier', '', 9)
        self.set_fill_color(230, 230, 230)
        self.multi_cell(0, 5, code, 0, 1, 'L', 1)
        self.ln(2)

# Create PDF
pdf = PDF()
pdf.add_page()

# Title
pdf.set_font('Arial', 'B', 16)
pdf.cell(0, 10, 'Music Stem Extractor', 0, 1, 'C')
pdf.set_font('Arial', 'I', 10)
pdf.cell(0, 6, f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}', 0, 1, 'C')
pdf.ln(8)

# Overview
pdf.section_title('FINAL PROJECT SUMMARY')
pdf.body_text('You have built a command-line Python tool that downloads any song from a URL (YouTube, etc.) and uses AI (Demucs) to separate it into musical stems: vocals, drums, bass, melody (guitar/piano/synths), and instrumental (full backing track).')

# Stems Table
pdf.section_title('Available Stems')
pdf.body_text('- vocals     : isolated voice')
pdf.body_text('- drums      : kick, snare, hi-hats, cymbals')
pdf.body_text('- bass       : bass guitar or synth bass')
pdf.body_text('- melody     : guitars, piano, synths, strings, horns (respectful name for "other")')
pdf.body_text('- instrumental: full beat, no vocals')

# Project Structure
pdf.section_title('Project Structure')
pdf.code_block("""E:\\fpga_code\\music_extractor\\
├── extractor.py               # Main script
├── downloads\\                 # Temporary MP3 folder
├── output\\                    # Extracted stems (your results)
└── separated\\                 # Demucs output (all 4 stems)""")

# How It Works
pdf.section_title('How It Works')
pdf.body_text('1. Download - yt-dlp grabs best audio, converts to MP3, extracts track title.')
pdf.body_text('2. Separate - Demucs (htdemucs model) splits into 4 stems: vocals, drums, bass, other.')
pdf.body_text('3. Instrumental - subtracts vocals from original to create no_vocals.wav.')
pdf.body_text('4. Extract & Name - copies requested stem to output/ as [Track Name]_[stem].wav.')
pdf.body_text('5. Cleanup (optional) - deletes temporary files.')

# Usage Examples
pdf.section_title('Usage Examples')
pdf.code_block("""python extractor.py "URL"                 # instrumental (default)
python extractor.py "URL" drums
python extractor.py "URL" bass
python extractor.py "URL" melody
python extractor.py "URL" vocals""")

# Dependencies
pdf.section_title('Dependencies (one-time install)')
pdf.code_block("pip install yt-dlp demucs torch torchaudio static-ffmpeg soundfile")

# Performance
pdf.section_title('Performance')
pdf.body_text('- First run - downloads ~80MB AI model once.')
pdf.body_text('- Processing speed - ~14-15 seconds of audio per real second (3-min song ~12-15 sec).')
pdf.body_text('- Output format - 44.1kHz 16-bit WAV (lossless).')
pdf.body_text('- File size - ~30MB per 3-min stem.')

# Key Features
pdf.section_title('What Makes It Special')
pdf.body_text('- Respectful naming - "melody" instead of "other".')
pdf.body_text('- One-click instrumental - karaoke/beat tracks instantly.')
pdf.body_text('- No manual ffmpeg installation - static-ffmpeg handles Windows.')
pdf.body_text('- Clean output - files named after real song title.')

# Example Run
pdf.section_title('Real-World Example')
pdf.code_block("""python extractor.py "https://youtu.be/uJ_1HMAGb4k" melody

Output:
Processing: https://youtu.be/uJ_1HMAGb4k
Target: melody
Downloaded: Uptown Funk
Separating audio into 4 stems...
100% [==============================] 415.35/415.35 [00:28<00:00, 14.7s/s]
Separation complete
Saved to: output\\Uptown Funk_melody.wav""")

# Output
pdf.output('music_extractor_summary.pdf')
print("PDF created: music_extractor_summary.pdf")