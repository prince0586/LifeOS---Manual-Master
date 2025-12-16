import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime
import os
from dotenv import load_dotenv

# Import our custom modules
from utils.pdf_processor import extract_text_from_pdf
from utils.ai_agent import configure_genai, analyze_manual_metadata, get_manual_chat_response
# NEW: Import the data manager
from utils.data_manager import load_library, save_library

# Load environment variables (local dev)
load_dotenv()

# --- PAGE CONFIG ---
st.set_page_config(
    page_title="LifeOS: Manual Master",
    page_icon="🛡️",
    layout="wide"
)

# --- SESSION STATE ---
# UPDATED: Load from disk instead of starting empty
if "library" not in st.session_state:
    st.session_state.library = load_library() 

if "messages" not in st.session_state:
    st.session_state.messages = []

# --- SIDEBAR & SETUP ---
with st.sidebar:
    # Optional: Display Logo if it exists
    if os.path.exists("assets/logo.png"):
        st.image("assets/logo.png", width=100)
        
    st.header("⚙️ System Control")
    
    # Try to get key from .env first, otherwise ask user
    env_key = os.getenv("GOOGLE_API_KEY")
    
    if env_key:
        api_key = env_key
        st.success("API Key detected from environment")
    else:
        api_key = st.text_input("Enter Google API Key", type="password")
        
    if api_key:
        configure_genai(api_key)
        
    # Add a clear data button for testing
    if st.button("Clear All Data"):
        st.session_state.library = []
        save_library([])
        st.rerun()

# --- CRITICAL ALERT SYSTEM ---
def check_critical_alerts():
    """Checks for warranties expiring in the next 30 days."""
    if st.session_state.library:
        alerts = []
        today = datetime.now()
        
        for item in st.session_state.library:
            try:
                expiry = pd.to_datetime(item['warranty_end'])
                days_left = (expiry - today).days
                if 0 <= days_left <= 30:
                    alerts.append(f"⚠️ **{item['name']}** expires in {days_left} days!")
            except:
                pass # Skip invalid dates
        
        if alerts:
            st.error("🚨 ACTION REQUIRED: Upcoming Expirations")
            for alert in alerts:
                st.write(alert)
            st.divider()

# --- MAIN UI ---
st.title("🛡️ LifeOS: Manual Master")
check_critical_alerts()

tab1, tab2, tab3 = st.tabs(["📥 Ingestion", "📊 Dashboard", "🔧 Support Chat"])

# --- TAB 1: INGESTION ---
with tab1:
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("Add New Device")
        uploaded_file = st.file_uploader("Upload Manual (PDF)", type="pdf")
        p_date = st.date_input("Purchase Date", datetime.today())
        
        if st.button("Analyze & Store"):
            if not api_key:
                st.warning("Please provide an API Key first.")
            elif not uploaded_file:
                st.warning("Please upload a PDF.")
            else:
                with st.spinner("Agent is reading manual..."):
                    raw_text = extract_text_from_pdf(uploaded_file)
                    meta_data = analyze_manual_metadata(raw_text, str(p_date))
                    
                    if meta_data:
                        entry = {
                            "name": meta_data.get('product_name', 'Unknown Device'),
                            "warranty_end": meta_data.get('expiration_date', str(datetime.today().date())),
                            "details": meta_data.get('warranty_period_found', 'Unknown'),
                            "tip": meta_data.get('maintenance_tip', 'None'),
                            "full_text": raw_text
                        }
                        
                        # Add to session state
                        st.session_state.library.append(entry)
                        
                        # UPDATED: Save to Disk immediately
                        save_library(st.session_state.library)
                        
                        st.success(f"Added {entry['name']} and saved to database!")
                    else:
                        st.error("Failed to extract data. The PDF might be image-based (OCR needed).")

    with col2:
        st.info("💡 Tip: The AI calculates the expiration date automatically based on the warranty terms found in the text.")

# --- TAB 2: DASHBOARD ---
with tab2:
    if st.session_state.library:
        df = pd.DataFrame(st.session_state.library)
        df['warranty_end'] = pd.to_datetime(df['warranty_end'])
        df['Days Left'] = (df['warranty_end'] - datetime.now()).dt.days
        df['Status'] = df['Days Left'].apply(lambda x: "✅ Active" if x > 0 else "❌ Expired")
        
        # Metrics
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Total Devices", len(df))
        col_b.metric("Active", len(df[df['Status'] == "✅ Active"]))
        col_c.metric("Expired", len(df[df['Status'] == "❌ Expired"]))
        
        # Timeline
        try:
            fig = px.timeline(df, x_start=datetime.now(), x_end="warranty_end", y="name", color="Status", title="Warranty Timeline")
            st.plotly_chart(fig, use_container_width=True)
        except Exception as e:
            st.warning("Not enough data to generate timeline yet.")
        
        # Data Table
        st.dataframe(
            df[['name', 'warranty_end', 'Status', 'Days Left', 'tip']],
            use_container_width=True
        )
    else:
        st.info("Library is empty. Upload a manual in Tab 1.")

# --- TAB 3: CHAT ---
with tab3:
    st.subheader("Talk to your Manuals")
    if st.session_state.library:
        device_names = [item['name'] for item in st.session_state.library]
        selected_device = st.selectbox("Select Device", device_names)
        
        # Get context
        device_data = next(item for item in st.session_state.library if item['name'] == selected_device)
        
        # Chat History Display
        for msg in st.session_state.messages:
            st.chat_message(msg["role"]).write(msg["content"])
            
        # Chat Input
        if prompt := st.chat_input(f"Ask about {selected_device}..."):
            st.session_state.messages.append({"role": "user", "content": prompt})
            st.chat_message("user").write(prompt)
            
            with st.spinner("Thinking..."):
                response = get_manual_chat_response(selected_device, device_data['full_text'], prompt)
                st.session_state.messages.append({"role": "assistant", "content": response})
                st.chat_message("assistant").write(response)
    else:
        st.write("Upload a manual to enable chat.")