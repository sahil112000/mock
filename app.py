import streamlit as st
import json
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, NotFound

# --- 1. CONFIGURATION ---
st.set_page_config(page_title="Personal Interview Coach", layout="centered")

# --- 2. SMART KEY LOADER ---
# Use secrets for security, or fall back to direct keys for local testing
API_KEYS = []

# Try to load keys from Streamlit Secrets (Best for Deployment)
if "GEMINI_KEY_1" in st.secrets:
    API_KEYS.append(st.secrets["GEMINI_KEY_1"])
if "GEMINI_KEY_2" in st.secrets:
    API_KEYS.append(st.secrets["GEMINI_KEY_2"])

# Stop if no keys are found
if not API_KEYS:
    st.error("No API Keys found in Secrets. Please add them in the App Settings.")
    st.stop()

# --- 3. LOAD DATA ---
@st.cache_data
def load_questions():
    try:
        with open('questions.json', 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        st.error("questions.json not found!")
        return []

questions = load_questions()

# --- 4. SESSION STATE ---
if 'current_index' not in st.session_state:
    st.session_state.current_index = 0
if 'history' not in st.session_state:
    st.session_state.history = {}

# --- 5. THE FAILOVER ENGINE ---
def generate_smart(prompt, audio_bytes):
    """
    Tries your preferred 'gemini-flash-latest' with Key 1 & 2.
    If that fails, falls back to specific 'gemini-1.5-flash'.
    """
    # Priority 1: The model you asked for
    # Priority 2: The specific stable version (Backup)
    models_to_try = ["gemini-flash-latest", "gemini-1.5-flash"]
    last_error = None
    
    for model_name in models_to_try:
        for i, key in enumerate(API_KEYS):
            try:
                genai.configure(api_key=key)
                model = genai.GenerativeModel(model_name)
                
                response = model.generate_content([
                    prompt,
                    {"mime_type": "audio/mp3", "data": audio_bytes}
                ])
                return response, model_name # Success!
                
            except ResourceExhausted:
                st.toast(f"⚠️ Key {i+1} hit limit. Switching key...", icon="🔄")
                continue # Try next key
            except NotFound:
                break # Model name wrong, try next model
            except Exception as e:
                last_error = e
                break 
        
        # If loop finishes without returning, we try the next model
        st.toast(f"⚠️ Switching to backup model...", icon="⬇️")

    raise last_error if last_error else Exception("All Keys/Models failed.")

# --- 6. APP UI ---
st.title("🎙️ AI Interview Coach")

if st.session_state.current_index >= len(questions):
    st.balloons()
    st.header("🎉 Done!")
    
    scores = [d['score'] for d in st.session_state.history.values() if 'score' in d]
    if scores:
        avg = sum(scores) / len(scores)
        st.metric("Final Score", f"{avg:.1f} / 10")
    
    st.subheader("Report")
    for i, q in enumerate(questions):
        q_id = str(q['id']) 
        if q_id in st.session_state.history:
            data = st.session_state.history[q_id]
            color = "green" if data['score'] >= 7 else "red"
            with st.expander(f"Q{i+1}: {q['question']} (:{color}[{data['score']}])"):
                st.write(data['feedback'])
    
    if st.button("Restart"):
        st.session_state.current_index = 0
        st.session_state.history = {}
        st.rerun()

else:
    q_data = questions[st.session_state.current_index]
    
    st.progress((st.session_state.current_index) / len(questions))
    st.markdown(f"### {q_data['question']}")

    with st.expander("Show Ideal Answer"):
        st.info(q_data['ideal_answer'])

    # Unique Key for Audio Widget
    audio_val = st.audio_input("Record Answer", key=f"rec_{st.session_state.current_index}")

    if audio_val:
        with st.status("Analyzing...", expanded=True) as status:
            try:
                audio_bytes = audio_val.read()
                
                prompt = f"""
                Act as a strict Interviewer.
                Question: "{q_data['question']}"
                Ideal Answer: "{q_data['ideal_answer']}"
                Task: Listen, Transcribe, Score (0-10), Feedback.
                Return JSON: {{ "transcript": "", "score": 0, "feedback": "", "pace": "" }}
                """
                
                # USING YOUR REQUESTED MODEL LOGIC
                response, used_model = generate_smart(prompt, audio_bytes)
                
                text = response.text.replace("```json", "").replace("```", "")
                data = json.loads(text)
                
                st.session_state.history[str(q_data['id'])] = data
                status.update(label=f"Done!", state="complete", expanded=False)
                
                c1, c2 = st.columns(2)
                c1.metric("Score", f"{data['score']}/10")
                c2.metric("Pace", data.get("pace", "N/A"))
                st.write(f"**Feedback:** {data['feedback']}")
                
            except Exception as e:
                st.error(f"Error: {e}")

    st.write("---")
    c1, c2, c3 = st.columns([1,1,1])
    with c1: 
        if st.button("⬅️ Back") and st.session_state.current_index > 0:
            st.session_state.current_index -= 1
            st.rerun()
    with c2:
        if st.button("🔄 Retry"):
            if str(q_data['id']) in st.session_state.history:
                del st.session_state.history[str(q_data['id'])]
            st.rerun()
    with c3:
        if st.button("Next ➡️"):
            st.session_state.current_index += 1
            st.rerun()