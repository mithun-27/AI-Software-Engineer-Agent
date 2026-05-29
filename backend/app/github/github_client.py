import requests
from typing import Dict, Any, List, Optional
import logging

from backend.app.config import settings

logger = logging.getLogger(__name__)

class GitHubClient:
    def __init__(self, token: Optional[str] = None):
        self.token = token or settings.GITHUB_TOKEN
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        if self.token:
            self.headers["Authorization"] = f"Bearer {self.token}"

    def has_auth(self) -> bool:
        return bool(self.token)

    def create_pull_request(
        self, 
        repo_fullname: str, 
        title: str, 
        body: str, 
        head: str, 
        base: str = "main"
    ) -> Dict[str, Any]:
        """
        Creates a Pull Request in the target GitHub repository.
        repo_fullname should be formatted as "owner/repository-name".
        """
        if not self.has_auth():
            return {
                "success": False,
                "error": "GitHub Authentication Token is not configured. Add GITHUB_TOKEN to environment."
            }

        url = f"https://api.github.com/repos/{repo_fullname}/pulls"
        payload = {
            "title": title,
            "body": body,
            "head": head,
            "base": base
        }

        try:
            response = requests.post(url, json=payload, headers=self.headers, timeout=20)
            if response.status_code == 201:
                pr_data = response.json()
                logger.info(f"PR created successfully: {pr_data.get('html_url')}")
                return {
                    "success": True,
                    "html_url": pr_data.get("html_url"),
                    "number": pr_data.get("number"),
                    "data": pr_data
                }
            else:
                logger.error(f"GitHub PR failed: {response.status_code} - {response.text}")
                return {
                    "success": False,
                    "error": f"API error {response.status_code}: {response.json().get('message', response.text)}"
                }
        except Exception as e:
            logger.error(f"GitHub client request error: {e}")
            return {
                "success": False,
                "error": f"Exception during request: {str(e)}"
            }

    def fetch_issues(self, repo_fullname: str, state: str = "open") -> List[Dict[str, Any]]:
        """
        Fetches repository issues (which can serve as inputs to our AI Agent).
        """
        if not self.has_auth():
            logger.warning("No GitHub Token configured, skipping issues retrieval.")
            return []

        url = f"https://api.github.com/repos/{repo_fullname}/issues"
        params = {"state": state}
        try:
            response = requests.get(url, headers=self.headers, params=params, timeout=20)
            if response.status_code == 200:
                # Return issues (filtering out Pull Requests which GitHub returns in same list)
                issues = response.json()
                return [issue for issue in issues if "pull_request" not in issue]
            else:
                logger.error(f"GitHub issues fetch failed: {response.status_code}")
                return []
        except Exception as e:
            logger.error(f"GitHub client fetch issues exception: {e}")
            return []
