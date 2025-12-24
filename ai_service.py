import os
import google.generativeai as genai
import json

# Configure the API key
# Ideally this should be set in your environment variables
# os.environ["GEMINI_API_KEY"] = "YOUR_API_KEY" 

def configure_genai():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Warning: GEMINI_API_KEY not found in environment variables.")
        return False
    genai.configure(api_key=api_key)
    return True

def get_chat_response(user_message, system_data):
    """
    Generates a response from the Gemini AI model based on the user's message
    and the current system data context.
    """
    if not configure_genai():
        return "Error: API Key not configured. Please set the GEMINI_API_KEY environment variable."

    try:
        # Use the flash model for speed as requested
        model = genai.GenerativeModel('gemini-2.5-flash')

        # Prepare context from system data
        context_str = json.dumps(system_data, indent=2)
        
        prompt = f"""
        You are an AI advisory system for a vertical farming facility called 'NeonGrowth'.
        You have access to the real-time data of the facility.
        
        Current System Data (JSON format):
        {context_str}
        
        User Query: {user_message}
        
        Instructions:
        1. Analyze the system data to answer the user's query.
        2. Be concise, professional, and helpful.
        3. If the user asks about specific cameras or plants, look up their IDs in the data.
        4. If everything looks good, say so. If there are issues (e.g., low growth, bad status), highlight them.
        5. Do not simply dump the JSON data; interpret it for the user.
        """

        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error communicating with AI service: {str(e)}"
