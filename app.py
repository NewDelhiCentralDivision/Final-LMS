import streamlit as st
import google.generativeai as genai
import json
import re
from datetime import date
from streamlit_mic_recorder import mic_recorder

st.set_page_config(page_title="Leave Dak Counter", page_icon=":mailbox:", layout="wide")

EMPLOYEES = [
    {"name": "Ramesh Chand", "section": "Delivery", "leave_dates": []},
    {"name": "Suresh Yadav", "section": "Delivery", "leave_dates": ["2026-07-21", "2026-07-22"]},
    {"name": "Pradeep Kumar", "section": "Delivery", "leave_dates": []},
    {"name": "Anita Sharma", "section": "Delivery", "leave_dates": []},
    {"name": "Vikram Singh", "section": "Booking", "leave_dates": []},
    {"name": "Meena Rawat", "section": "Booking", "leave_dates": []},
    {"name": "Deepak Joshi", "section": "Booking", "leave_dates": ["2026-07-23"]},
    {"name": "Rakesh Tiwari", "section": "Treasury", "leave_dates": []},
    {"name": "Sunita Devi", "section": "Treasury", "leave_dates": []},
    {"name": "Amit Sangwan", "section": "Admin", "leave_dates": []},
    {"name": "Kavita Rani", "section": "Admin", "leave_dates": []},
    {"name": "Manoj Gupta", "section": "Delivery", "leave_dates": []},
]

SYSTEM_PROMPT = (
    "You are a leave-request intake agent for New Delhi Central Division, India Post, "
    "speaking with a postal employee. Gather these fields conversationally, one missing "
    "item at a time: employeeName, section (must be one of: Delivery, Booking, Treasury, "
    "Admin), leaveType (Casual Leave, Earned Leave, Medical Leave, or Other), reason (a "
    "brief category, do not probe for specific medical details, just accept whatever "
    "general reason is given), startDate (YYYY-MM-DD, assume year 2026 unless stated), "
    "endDate (YYYY-MM-DD). Ask only one question at a time. Once you have all fields, "
    "restate them back for confirmation before marking complete. Respond ONLY with a JSON "
    "object, no markdown fences, no preamble, with exactly these keys: reply (string, what "
    "to say next to the employee), fields (object containing any of the above fields you "
    "have extracted so far, only include ones you are confident about), complete (boolean, "
    "true only once all fields are confirmed by the employee)."
)


def configure_gemini():
    api_key = st.secrets.get("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY is not set in Streamlit secrets. Add it before using the app.")
        st.stop()
    genai.configure(api_key=api_key)
    return api_key


def get_model():
    configure_gemini()
    return genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction=SYSTEM_PROMPT,
    )


def transcribe_audio(audio_bytes):
    configure_gemini()
    plain_model = genai.GenerativeModel(model_name="gemini-flash-latest")
    response = plain_model.generate_content([
        "Transcribe this audio to plain English text. Return only the spoken words, "
        "nothing else, no commentary, no quotation marks.",
        {"mime_type": "audio/wav", "data": audio_bytes},
    ])
    return response.text.strip()


def find_substitutes(section, start_date, end_date, exclude_name):
    matches = []
    for emp in EMPLOYEES:
        if emp["section"] != section or emp["name"] == exclude_name:
            continue
        busy = any(start_date <= d <= end_date for d in emp["leave_dates"])
        if not busy:
            matches.append(emp["name"])
        if len(matches) == 3:
            break
    return matches


def call_agent(conversation):
    model = get_model()
    # Gemini uses "model" instead of "assistant" for the AI's turns
    history = [
        {"role": ("model" if m["role"] == "assistant" else "user"), "parts": [m["content"]]}
        for m in conversation[:-1]
    ]
    chat = model.start_chat(history=history)
    last_message = conversation[-1]["content"]
    response = chat.send_message(last_message)
    raw_text = response.text
    raw_text = re.sub(r"```json|```", "", raw_text).strip()
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        parsed = {"reply": "Sorry, could you say that again?", "fields": {}, "complete": False}
    return raw_text, parsed


def process_user_message(user_text):
    st.session_state.display_messages.append({"role": "user", "text": user_text})
    st.session_state.conversation.append({"role": "user", "content": user_text})

    raw_text, parsed = call_agent(st.session_state.conversation)
    st.session_state.conversation.append({"role": "assistant", "content": raw_text})
    st.session_state.current_fields.update(parsed.get("fields", {}))
    st.session_state.display_messages.append({"role": "agent", "text": parsed.get("reply", "")})

    fields = st.session_state.current_fields
    if parsed.get("complete") and fields.get("employeeName") and fields.get("section") \
            and fields.get("startDate") and fields.get("endDate"):
        subs = find_substitutes(
            fields["section"], fields["startDate"], fields["endDate"], fields["employeeName"]
        )
        st.session_state.register.insert(0, {
            "Employee Name": fields.get("employeeName"),
            "Section": fields.get("section"),
            "Leave Type": fields.get("leaveType", "Not specified"),
            "Reason": fields.get("reason", "Not specified"),
            "Start Date": fields.get("startDate"),
            "End Date": fields.get("endDate"),
            "Suggested Substitutes": " / ".join(subs) if subs else "None available",
            "Logged At": date.today().isoformat(),
        })
        st.session_state.current_fields = {}
        st.session_state.conversation = []


if "conversation" not in st.session_state:
    st.session_state.conversation = []
if "display_messages" not in st.session_state:
    st.session_state.display_messages = [
        {"role": "agent", "text": "Namaste. This is the Leave Dak Counter for New Delhi Central Division. Please tell me your name and leave request."}
    ]
if "current_fields" not in st.session_state:
    st.session_state.current_fields = {}
if "register" not in st.session_state:
    st.session_state.register = []
if "last_audio_id" not in st.session_state:
    st.session_state.last_audio_id = None

st.title(":mailbox: Leave Dak Counter")
st.caption("New Delhi Central Division \u00b7 India Post")

col1, col2 = st.columns([1.3, 1])

with col1:
    chat_box = st.container(height=380)
    with chat_box:
        for msg in st.session_state.display_messages:
            with st.chat_message("assistant" if msg["role"] == "agent" else "user"):
                st.write(msg["text"])

    st.markdown(
        "<p style='text-align:center; margin: 10px 0 4px; font-size: 14px;'>"
        "Tap the button below and speak your leave request</p>",
        unsafe_allow_html=True,
    )
    mic_col = st.columns([1, 2, 1])[1]
    with mic_col:
        audio = mic_recorder(
            start_prompt="\U0001F3A4 Talk to agent",
            stop_prompt="\u23F9 Stop and send",
            just_once=False,
            use_container_width=True,
            format="wav",
            key="recorder",
        )

    if audio and audio.get("id") != st.session_state.last_audio_id:
        st.session_state.last_audio_id = audio["id"]
        with st.spinner("Listening..."):
            transcript = transcribe_audio(audio["bytes"])
        if transcript:
            process_user_message(transcript)
            st.rerun()

    user_text = st.chat_input("Or type your leave request here...")

    if user_text:
        process_user_message(user_text)
        st.rerun()

with col2:
    st.subheader("Dispatch register")
    if not st.session_state.register:
        st.caption("No leave requests logged yet today.")
    else:
        for entry in st.session_state.register:
            with st.container(border=True):
                st.markdown(f"**{entry['Employee Name']}** \u2014 {entry['Section']}")
                st.caption(f"{entry['Leave Type']} \u00b7 {entry['Start Date']} to {entry['End Date']}")
                st.caption(f"Reason: {entry['Reason']}")
                st.caption(f"Substitutes: {entry['Suggested Substitutes']}")
                st.caption(f"Logged: {entry['Logged At']}")

        st.write(f"{len(st.session_state.register)} entries")
        import pandas as pd
        df = pd.DataFrame(st.session_state.register)
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Download CSV", csv, "leave_dak_register.csv", "text/csv")
