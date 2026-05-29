import json
import logging
import requests
from typing import List, Dict, Any, Optional

from backend.app.config import settings

logger = logging.getLogger(__name__)

class LLMClient:
    def __init__(self):
        self.ollama_url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        self.ollama_embed_url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/embeddings"
        self.model = settings.OLLAMA_MODEL
        
        # Check fallback API keys
        self.openai_key = os.environ.get("OPENAI_API_KEY")
        self.gemini_key = os.environ.get("GEMINI_API_KEY")

    def generate_chat(
        self, 
        messages: List[Dict[str, str]], 
        system_prompt: Optional[str] = None, 
        json_mode: bool = False
    ) -> str:
        """
        Generates chat completion using Ollama, fallback to OpenAI or Gemini if configured.
        """
        # Inject system prompt if provided
        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        formatted_messages.extend(messages)

        # Fallback to OpenAI if key provided
        if self.openai_key:
            return self._call_openai(formatted_messages, json_mode)

        # Fallback to Gemini if key provided
        if self.gemini_key:
            return self._call_gemini(formatted_messages, json_mode)

        # Default Ollama call
        return self._call_ollama(formatted_messages, json_mode)

    def generate_embedding(self, text: str) -> List[float]:
        """
        Generates embedding vector for local RAG search.
        """
        if self.openai_key:
            return self._embed_openai(text)
        
        # Default Ollama embeddings
        try:
            payload = {
                "model": self.model,
                "prompt": text
            }
            response = requests.post(self.ollama_embed_url, json=payload, timeout=30)
            if response.status_code == 200:
                return response.json().get("embedding", [])
            else:
                logger.warning(f"Ollama embedding failed with code {response.status_code}. Using zero-vector.")
        except Exception as e:
            logger.error(f"Ollama embedding request error: {e}. Ensure Ollama is running.")
            
        # Return dummy vector if it fails to avoid breaking execution
        return [0.0] * 384  # Standard small embedding size

    def _call_ollama(self, messages: List[Dict[str, str]], json_mode: bool) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
        }
        if json_mode:
            payload["format"] = "json"

        try:
            response = requests.post(self.ollama_url, json=payload, timeout=90)
            if response.status_code == 200:
                result = response.json()
                return result.get("message", {}).get("content", "")
            else:
                raise Exception(f"Ollama API returned status code {response.status_code}: {response.text}")
        except requests.exceptions.ConnectionError:
            raise Exception(
                f"Could not connect to Ollama at {settings.OLLAMA_BASE_URL}. "
                f"Please verify Ollama is running (e.g. `ollama run {self.model}`)."
            )
        except Exception as e:
            raise Exception(f"Ollama Error: {str(e)}")

    def _call_openai(self, messages: List[Dict[str, str]], json_mode: bool) -> str:
        headers = {
            "Authorization": f"Bearer {self.openai_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "gpt-4o-mini",
            "messages": messages
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=60
            )
            if response.status_code == 200:
                return response.json()["choices"][0]["message"]["content"]
            else:
                raise Exception(f"OpenAI API failed: {response.text}")
        except Exception as e:
            logger.error(f"OpenAI call failed: {e}. Falling back to local Ollama.")
            return self._call_ollama(messages, json_mode)

    def _call_gemini(self, messages: List[Dict[str, str]], json_mode: bool) -> str:
        # Convert standard openai message format to Gemini format
        contents = []
        system_instruction = None
        
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            if role == "system":
                system_instruction = {"parts": [{"text": content}]}
            else:
                gemini_role = "user" if role == "user" else "model"
                contents.append({
                    "role": gemini_role,
                    "parts": [{"text": content}]
                })

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.gemini_key}"
        payload = {
            "contents": contents
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction
        if json_mode:
            payload["generationConfig"] = {"responseMimeType": "application/json"}

        try:
            response = requests.post(url, json=payload, timeout=60)
            if response.status_code == 200:
                res_data = response.json()
                return res_data["candidates"][0]["content"]["parts"][0]["text"]
            else:
                raise Exception(f"Gemini API failed: {response.text}")
        except Exception as e:
            logger.error(f"Gemini call failed: {e}. Falling back to local Ollama.")
            return self._call_ollama(messages, json_mode)

    def _embed_openai(self, text: str) -> List[float]:
        headers = {
            "Authorization": f"Bearer {self.openai_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "input": text,
            "model": "text-embedding-3-small"
        }
        try:
            response = requests.post(
                "https://api.openai.com/v1/embeddings",
                headers=headers,
                json=payload,
                timeout=30
            )
            if response.status_code == 200:
                return response.json()["data"][0]["embedding"]
        except Exception as e:
            logger.error(f"OpenAI embedding failed: {e}")
        return [0.0] * 1536  # Default size for text-embedding-3-small

# Helper to import standard os
import os
