from flask import Flask, request, render_template, redirect, url_for, flash, session
import pandas as pd
import os
import requests
import io
import base64
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Change this to a strong secret key

UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Your Gemini API key included here
GEMINI_API_KEY = "AIzaSyAnUYmsnLSjkqvetQVLwBdc1BEPvlNt7pA"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"

def save_plot(df):
    if df is not None and 'Category' in df.columns:
        category_spending = df[df['Amount'] < 0].groupby('Category')['Amount'].sum().abs()
        plt.figure(figsize=(4, 4))
        category_spending.plot.pie(autopct='%1.1f%%', startangle=140)
        plt.title('Spending by Category')
        plt.ylabel('')
        plt.tight_layout()
        chart = io.BytesIO()
        plt.savefig(chart, format='png')
        plt.close()
        chart.seek(0)
        plot_data = base64.b64encode(chart.read()).decode('utf8')
        return f'data:image/png;base64,{plot_data}'
    return None

def get_summary(df, csv_type):
    if df is None:
        return {}
    if csv_type == 'transactions':
        total_income = df[df['Amount'] > 0]['Amount'].sum()
        total_expenses = df[df['Amount'] < 0]['Amount'].sum()
        savings = total_income + total_expenses
        return {
            'total_income': total_income,
            'total_expenses': abs(total_expenses),
            'savings': savings
        }
    # Add more summary logic for other CSV types here as needed
    return {}

def ask_gemini(user_message, budget, df):
    try:
        income = df[df['Amount'] > 0]['Amount'].sum()
        expenses = abs(df[df['Amount'] < 0]['Amount'].sum())
        savings = income - expenses
        summary = (
            f"Summary of user's finances:\n"
            f"Total Income: ${income:.2f}\n"
            f"Total Expenses: ${expenses:.2f}\n"
            f"Savings: ${savings:.2f}\n"
            f"Budget: ${budget}\n"
        )
    except Exception:
        summary = f"Budget: ${budget}\n"
    full_prompt = summary + user_message

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }
    data = {
        "contents": [{"role": "user", "parts": [{"text": full_prompt}]}]
    }
    response = requests.post(GEMINI_API_URL, headers=headers, json=data)
    result = response.json()
    if "candidates" in result and len(result["candidates"]) > 0:
        return result["candidates"][0]["content"]["parts"][0]["text"]
    elif "error" in result:
        return "Gemini API error: " + result["error"].get("message", "Unknown error")
    else:
        return "No response from Gemini API."

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file part')
            return redirect(request.url)
        file = request.files['file']
        if file.filename == '':
            flash('No selected file')
            return redirect(request.url)
        if not file.filename.endswith('.csv'):
            flash("Please upload a CSV file.")
            return redirect(request.url)
        csv_type = request.form.get('csv_type', 'transactions')
        filename = f"{csv_type}_{file.filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        session['filepath'] = filepath
        session['csv_type'] = csv_type
        flash(f"{csv_type.capitalize()} file uploaded successfully!")
        return redirect(url_for('dashboard'))
    return render_template('upload.html')

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    filepath = session.get('filepath')
    csv_type = session.get('csv_type', 'transactions')
    if not filepath or not os.path.isfile(filepath):
        flash("Please upload a CSV file first.")
        return redirect(url_for('upload'))
    df = pd.read_csv(filepath)
    summary = get_summary(df, csv_type)
    plot = save_plot(df)
    budget = session.get('budget', None)
    budget_message = None
    if request.method == 'POST':
        try:
            budget_input = float(request.form.get('budget'))
            session['budget'] = budget_input
            if 'total_expenses' in summary and summary['total_expenses'] > budget_input:
                budget_message = f"Warning! You exceeded your budget by ${summary['total_expenses'] - budget_input:.2f}."
            else:
                budget_message = f"You are within your budget of ${budget_input}."
        except:
            budget_message = "Invalid budget amount."
    return render_template('dashboard.html', data=df.head().to_html(index=False), summary=summary, plot=plot, budget=budget, budget_message=budget_message)

@app.route('/chat', methods=['GET', 'POST'])
def chat():
    filepath = session.get('filepath')
    if not filepath or not os.path.isfile(filepath):
        flash("Please upload a CSV file first.")
        return redirect(url_for('upload'))
    df = pd.read_csv(filepath)
    budget = session.get('budget', 2000)
    chat_response = None
    if request.method == 'POST':
        user_input = request.form.get('user_input', '')
        chat_response = ask_gemini(user_input, budget, df)
    return render_template('chat.html', chat_response=chat_response)

if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)
