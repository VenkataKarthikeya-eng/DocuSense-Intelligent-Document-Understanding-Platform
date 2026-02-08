from nltk.probability import FreqDist
from nltk.corpus import stopwords
from nltk.tokenize import sent_tokenize, word_tokenize
from flask import Flask, render_template, request, jsonify, send_file
from textblob import TextBlob
import re
import os
from fpdf import FPDF
from docx import Document
from io import BytesIO
import PyPDF2
import tempfile

# Create upload folder if it doesn't exist
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx'}

app = Flask(__name__)
app.debug = True  # Enable debug mode to see detailed error messages
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_pdf(file_path):
    with open(file_path, 'rb') as file:
        pdf_reader = PyPDF2.PdfReader(file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text()
    return text

def extract_text_from_docx(file_path):
    doc = Document(file_path)
    return ' '.join([paragraph.text for paragraph in doc.paragraphs])

def analyze_word_repetition(text):
    # Tokenize and clean the text
    words = word_tokenize(text.lower())
    stop_words = set(stopwords.words('english'))
    
    # Filter out stopwords and non-alphabetic words
    words = [word for word in words if word.isalpha() and word not in stop_words]
    
    # Count frequencies
    word_freq = FreqDist(words)
    
    # Get top 10 most common words
    return word_freq.most_common(10)

# Function to process and generate a summary
def generate_summary(text):
    # Tokenization
    sentences = sent_tokenize(text)

    # Preprocess the text: remove stopwords, punctuation, and tokenize words
    stop_words = set(stopwords.words("english"))
    preprocessed_sentences = []
    for sentence in sentences:
        words = word_tokenize(sentence)
        filtered_words = [
            word for word in words if word.lower() not in stop_words]
        preprocessed_sentences.append(filtered_words)

    # Calculate word frequency
    flat_preprocessed_words = [
        word for sentence in preprocessed_sentences for word in sentence]
    word_freq = FreqDist(flat_preprocessed_words)

    # Score sentences based on word frequency
    sentence_scores = {}
    for i, sentence in enumerate(preprocessed_sentences):
        for word in sentence:
            if word in word_freq:
                if i in sentence_scores:
                    sentence_scores[i] += word_freq[word]
                else:
                    sentence_scores[i] = word_freq[word]

    # Generate a summary by selecting top sentences
    summary_sentences = []
    if sentence_scores:
        sorted_scores = sorted(sentence_scores.items(),
                               key=lambda x: x[1], reverse=True)
        # Select the top 3 sentences as the summary
        top_sentences = sorted_scores[:3]
        for index, _ in top_sentences:
            summary_sentences.append(sentences[index])

    # Join the summary sentences to create the final summary
    summary = ' '.join(summary_sentences)
    return summary

def analyze_sentiment(text):
    analysis = TextBlob(text)
    sentiment_score = analysis.sentiment.polarity
    if sentiment_score > 0.1:
        sentiment = "Positive"
    elif sentiment_score < -0.1:
        sentiment = "Negative"
    else:
        sentiment = "Neutral"
    return sentiment, sentiment_score

def count_words(text):
    words = word_tokenize(text)
    return len(words)

def analyze_word_frequency(text, search_word):
    words = word_tokenize(text.lower())
    search_word = search_word.lower()
    count = words.count(search_word)
    return count

def remove_word(text, word_to_remove):
    word_pattern = r'\b' + re.escape(word_to_remove) + r'\b'
    return re.sub(word_pattern, '', text, flags=re.IGNORECASE)

def export_to_pdf(original_text, summary, word_count, sentiment_info):
    class PDF(FPDF):
        def __init__(self):
            super().__init__()
            self.chapter_title = ""
            self.table_of_contents = []

        def header(self):
            # Add modern header with gradient-like effect
            self.set_fill_color(188, 42, 141)  # Your theme color #bc2a8d
            self.rect(0, 0, 220, 2, 'F')  # Top line
            
            # Title with professional formatting
            self.set_font('Arial', 'B', 20)
            self.set_text_color(51, 51, 51)
            self.cell(0, 20, 'Text Summary Report', 0, 1, 'C')
            
            # Subtitle with current chapter
            if self.chapter_title:
                self.set_font('Arial', 'I', 12)
                self.set_text_color(128, 128, 128)
                self.cell(0, 5, self.chapter_title, 0, 1, 'C')
            
            self.ln(5)
            
        def footer(self):
            self.set_y(-20)
            # Add gradient-like effect at bottom
            self.set_fill_color(188, 42, 141)  # Your theme color #bc2a8d
            self.rect(0, self.h - 2, 220, 2, 'F')  # Bottom line
            
            # Footer text
            self.set_font('Arial', 'I', 8)
            self.set_text_color(128, 128, 128)
            self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

        def chapter(self, title):
            self.chapter_title = title
            self.add_page()
            self.table_of_contents.append((title, self.page_no()))

        def create_table_of_contents(self):
            self.add_page()
            self.chapter_title = "Table of Contents"
            
            self.set_font('Arial', 'B', 16)
            self.set_text_color(51, 51, 51)
            self.cell(0, 10, 'Table of Contents', 0, 1, 'C')
            self.ln(10)
            
            self.set_font('Arial', '', 12)
            for title, page in self.table_of_contents:
                self.cell(0, 10, f'{title}{"."*(50-len(title))} {page}', 0, 1)

        def create_sentiment_gauge(self, sentiment_score):
            # Convert sentiment score from [-1,1] to [0,100]
            gauge_value = (float(sentiment_score) + 1) * 50
            
            # Draw gauge background
            self.set_fill_color(230, 230, 230)
            self.rect(30, self.get_y(), 150, 10, 'F')
            
            # Draw gauge value
            if gauge_value <= 50:  # Negative to neutral
                self.set_fill_color(255, 150, 150)  # Red
            else:  # Neutral to positive
                self.set_fill_color(150, 255, 150)  # Green
            self.rect(30, self.get_y(), gauge_value * 1.5, 10, 'F')
            
            # Add labels
            self.set_font('Arial', '', 8)
            self.set_y(self.get_y() + 12)
            self.cell(30, 10, 'Negative', 0, 0, 'L')
            self.cell(120, 10, 'Neutral', 0, 0, 'C')
            self.cell(30, 10, 'Positive', 0, 1, 'R')

    from datetime import datetime
    import re

    # Initialize PDF with custom features
    pdf = PDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    
    # Start with table of contents (will be filled later)
    pdf.chapter("Executive Summary")
    
    # Add date and time with icon-like symbol
    pdf.set_font("Arial", "I", 10)
    pdf.set_text_color(128, 128, 128)
    pdf.cell(0, 10, f"🕒 Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ln=True, align='R')
    
    # Add quick statistics box
    pdf.set_fill_color(245, 245, 245)
    pdf.rect(10, pdf.get_y(), 190, 30, 'F')
    pdf.set_font("Arial", "B", 11)
    pdf.set_text_color(51, 51, 51)
    
    # Calculate quick stats
    compression_ratio = (1 - len(summary.split()) / int(word_count)) * 100
    reading_time = int(int(word_count) / 200)  # Assuming 200 words per minute
    
    # Display quick stats in a modern layout
    pdf.set_xy(15, pdf.get_y() + 5)
    pdf.cell(60, 10, f"📊 Words: {word_count}", 0, 0)
    pdf.cell(60, 10, f"⚡ Compression: {compression_ratio:.1f}%", 0, 0)
    pdf.cell(60, 10, f"⏱️ Reading Time: {reading_time} min", 0, 1)
    
    pdf.ln(20)

    # Original Text Chapter
    pdf.chapter("Original Text Analysis")
    
    # Create text section with modern styling
    pdf.set_fill_color(240, 240, 240)
    pdf.set_font("Arial", "B", 14)
    pdf.set_text_color(51, 51, 51)
    
    # Add styled text container
    pdf.set_fill_color(250, 250, 250)
    pdf.rect(10, pdf.get_y(), 190, 5, 'F')  # Top border
    pdf.set_font("Arial", "", 11)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(10)
    pdf.multi_cell(0, 6, original_text)
    
    # Add word cloud visualization placeholder
    pdf.ln(10)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, "Key Terms Frequency", 0, 1, 'L')
    
    # Create simple word frequency visualization
    words = word_tokenize(original_text.lower())
    word_freq = FreqDist(words)
    top_words = [(word, freq) for word, freq in word_freq.items() 
                 if word.isalnum() and word not in stopwords.words('english')]
    top_words.sort(key=lambda x: x[1], reverse=True)
    top_words = top_words[:5]
    
    # Draw word frequency bars
    max_freq = max([freq for _, freq in top_words])
    for i, (word, freq) in enumerate(top_words):
        bar_width = (freq / max_freq) * 150
        pdf.set_fill_color(188, 42, 141)  # Your theme color
        pdf.rect(20, pdf.get_y(), bar_width, 5, 'F')
        pdf.set_font("Arial", "", 10)
        pdf.set_xy(20, pdf.get_y() + 6)
        pdf.cell(0, 5, f"{word}: {freq}", 0, 1)
        pdf.ln(3)
    
    pdf.ln(10)

    # Summary Chapter
    pdf.chapter("Generated Summary")
    
    # Create styled summary box
    pdf.set_fill_color(230, 240, 250)  # Light blue background
    pdf.rect(10, pdf.get_y(), 190, 10, 'F')
    pdf.set_font("Arial", "B", 12)
    pdf.set_text_color(51, 51, 51)
    pdf.cell(0, 10, "💡 Key Points Summary", 0, 1, 'L')
    
    # Add summary with styled quotation
    pdf.set_font("Arial", "", 12)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(5)
    pdf.multi_cell(0, 6, summary)
    
    # Add comparison metrics
    pdf.ln(10)
    original_sentences = len(sent_tokenize(original_text))
    summary_sentences = len(sent_tokenize(summary))
    reduction_ratio = (1 - summary_sentences/original_sentences) * 100
    
    pdf.set_font("Arial", "I", 10)
    pdf.set_text_color(128, 128, 128)
    pdf.cell(0, 5, f"📉 Reduced from {original_sentences} to {summary_sentences} sentences ({reduction_ratio:.1f}% reduction)", 0, 1, 'L')
    
    pdf.ln(10)

    # Detailed Analysis Chapter
    pdf.chapter("Detailed Analysis")
    
    # Sentiment Analysis Section
    pdf.set_font("Arial", "B", 14)
    pdf.set_text_color(51, 51, 51)
    pdf.cell(0, 10, "📊 Sentiment Analysis", 0, 1, 'L')
    pdf.ln(5)
    
    # Add sentiment gauge
    sentiment_score = 0
    if sentiment_info == "Positive":
        sentiment_score = 0.75
    elif sentiment_info == "Negative":
        sentiment_score = -0.75
    elif sentiment_info == "Neutral":
        sentiment_score = 0
    
    pdf.create_sentiment_gauge(sentiment_score)
    pdf.ln(20)
    
    # Advanced Statistics Section
    pdf.set_font("Arial", "B", 14)
    pdf.set_text_color(51, 51, 51)
    pdf.cell(0, 10, "📈 Text Analytics", 0, 1, 'L')
    pdf.ln(5)
    
    # Create modern statistics grid
    stats = [
        ["📝 Text Metrics", "Value"],
        ["Total Words", str(word_count)],
        ["Unique Words", str(len(set(word_tokenize(original_text.lower()))))],
        ["Sentences", str(len(sent_tokenize(original_text)))],
        ["Avg. Words per Sentence", f"{int(word_count)/len(sent_tokenize(original_text)):.1f}"],
        ["Sentiment", sentiment_info],
        ["Compression Ratio", f"{(1 - len(summary.split()) / int(word_count)) * 100:.1f}%"]
    ]
    
    # Modern table styling
    col_width = pdf.w / 2.5
    row_height = 8
    
    for i, row in enumerate(stats):
        if i == 0:  # Header row
            pdf.set_font("Arial", "B", 11)
            pdf.set_fill_color(188, 42, 141)  # Your theme color
            pdf.set_text_color(255, 255, 255)
        else:
            pdf.set_font("Arial", "", 11)
            pdf.set_text_color(0, 0, 0)
            pdf.set_fill_color(245, 245, 245) if i % 2 else pdf.set_fill_color(255, 255, 255)
        
        pdf.cell(col_width, row_height, row[0], 1, 0, 'L', 1)
        pdf.cell(col_width, row_height, row[1], 1, 1, 'L', 1)

    # Create Table of Contents at the beginning
    pdf.create_table_of_contents()
    
    # Save to BytesIO
    pdf_output = BytesIO()
    pdf.output(pdf_output)
    pdf_output.seek(0)
    return pdf_output

def export_to_docx(original_text, summary, word_count, sentiment_info):
    doc = Document()
    
    # Title
    doc.add_heading('Text Summary Report', 0)
    
    # Original Text
    doc.add_heading('Original Text:', level=1)
    doc.add_paragraph(original_text)
    
    # Summary
    doc.add_heading('Summary:', level=1)
    doc.add_paragraph(summary)
    
    # Statistics
    doc.add_heading('Statistics:', level=1)
    doc.add_paragraph(f"Word Count: {word_count}")
    doc.add_paragraph(f"Sentiment: {sentiment_info}")
    
    # Save to BytesIO
    docx_output = BytesIO()
    doc.save(docx_output)
    docx_output.seek(0)
    return docx_output

def export_to_txt(original_text, summary, word_count, sentiment_info):
    txt_output = BytesIO()
    content = f"""TEXT SUMMARY REPORT

ORIGINAL TEXT:
{original_text}

SUMMARY:
{summary}

STATISTICS:
Word Count: {word_count}
Sentiment: {sentiment_info}
"""
    txt_output.write(content.encode('utf-8'))
    txt_output.seek(0)
    return txt_output

@app.route('/export/<format>')
def export_summary(format):
    try:
        original_text = request.args.get('original_text', '')
        summary = request.args.get('summary', '')
        word_count = request.args.get('word_count', '0')
        sentiment_info = request.args.get('sentiment', '')

        if not original_text or not summary:
            return jsonify({'error': 'Missing required text data'}), 400

        # Decode URL-encoded text
        from urllib.parse import unquote
        original_text = unquote(original_text)
        summary = unquote(summary)
        sentiment_info = unquote(sentiment_info)

        if format == 'pdf':
            try:
                pdf_output = export_to_pdf(original_text, summary, word_count, sentiment_info)
                return send_file(
                    pdf_output,
                    mimetype='application/pdf',
                    as_attachment=True,
                    download_name='summary_report.pdf'
                )
            except Exception as e:
                app.logger.error(f"PDF generation error: {str(e)}")
                return jsonify({'error': 'Error generating PDF'}), 500

        elif format == 'docx':
            try:
                docx_output = export_to_docx(original_text, summary, word_count, sentiment_info)
                return send_file(
                    docx_output,
                    mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    as_attachment=True,
                    download_name='summary_report.docx'
                )
            except Exception as e:
                app.logger.error(f"DOCX generation error: {str(e)}")
                return jsonify({'error': 'Error generating DOCX'}), 500

        elif format == 'txt':
            try:
                txt_output = export_to_txt(original_text, summary, word_count, sentiment_info)
                return send_file(
                    txt_output,
                    mimetype='text/plain',
                    as_attachment=True,
                    download_name='summary_report.txt'
                )
            except Exception as e:
                app.logger.error(f"TXT generation error: {str(e)}")
                return jsonify({'error': 'Error generating TXT'}), 500

        else:
            return jsonify({'error': 'Invalid format'}), 400

    except Exception as e:
        app.logger.error(f"Export route error: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500


@app.route('/')
def home():
    return render_template('index.html', summary=None, dark_mode=False)

@app.route('/about')
def about():
    return render_template('about.html', dark_mode=False)

@app.route('/summarize', methods=['POST'])
def summarize():
    try:
        text = ""
        
        # Check if there's a file upload
        if 'file' in request.files:
            file = request.files['file']
            if file and file.filename and allowed_file(file.filename):
                filename = file.filename
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                
                # Save the file temporarily
                file.save(file_path)
                
                try:
                    # Extract text based on file type
                    file_ext = filename.rsplit('.', 1)[1].lower()
                    if file_ext == 'pdf':
                        text = extract_text_from_pdf(file_path)
                    elif file_ext in ['doc', 'docx']:
                        text = extract_text_from_docx(file_path)
                    elif file_ext == 'txt':
                        with open(file_path, 'r', encoding='utf-8') as f:
                            text = f.read()
                finally:
                    # Clean up the temporary file
                    if os.path.exists(file_path):
                        os.remove(file_path)
        
        # If no file was uploaded or file processing failed, use the text input
        if not text:
            text = request.form.get('input_text', '').strip()
        
        if not text:
            return render_template('index.html', error="No text provided or file is empty")
        
        # Get other form inputs
        search_word = request.form.get('search_word', '').strip()
        remove_word_request = request.form.get('remove_word', '').strip()
        
        # Process text based on remove word request
        if remove_word_request:
            text = remove_word(text, remove_word_request)
        
        # Generate summary and analyze
        summary = generate_summary(text)
        word_count = count_words(text)
        word_repetition = analyze_word_repetition(text)
        
        # Word frequency analysis if search word is provided
        word_frequency = 0
        if search_word:
            word_frequency = analyze_word_frequency(text, search_word)
        
        # Analyze sentiment for both texts
        original_sentiment, original_sentiment_score = analyze_sentiment(text)
        original_sentiment_score = round(original_sentiment_score, 2)
        
        summary_sentiment, summary_sentiment_score = analyze_sentiment(summary)
        summary_sentiment_score = round(summary_sentiment_score, 2)
        
        return render_template('index.html', 
                             summary=summary, 
                             original_text=text, 
                             original_sentiment=original_sentiment, 
                             original_sentiment_score=original_sentiment_score,
                             summary_sentiment=summary_sentiment, 
                             summary_sentiment_score=summary_sentiment_score,
                             word_count=word_count,
                             search_word=search_word,
                             word_frequency=word_frequency,
                             word_repetition=word_repetition,
                             dark_mode=False)
                             
    except Exception as e:
        app.logger.error(f"Error in summarize route: {str(e)}")
        return render_template('index.html', error=f"An error occurred: {str(e)}")

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)
