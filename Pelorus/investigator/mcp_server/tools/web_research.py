import ipaddress
import logging
import socket
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from trafilatura import extract, extract_metadata
from ddgs import DDGS
from config.agent_config import MAX_WEB_CHAR


logger = logging.getLogger(__name__)

def validate_public_url(url):
    """
    Validate an HTTP/HTTPS URL and reject local/private destinations.
    """
    parsed = urlsplit(str(url).strip())

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS URLs are allowed.")
    
    if not parsed.hostname:
        raise ValueError("URL hostname is missing.")

    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed.")

    hostname = parsed.hostname.lower()

    if hostname == "localhost" or hostname.endswith(".localhost") or hostname.endswith(".local"):
        raise ValueError("Local URLs cannot be fetched.")

    try:
        addresses = {item[4][0]
                     for item in socket.getaddrinfo(hostname, 
                                                    parsed.port or (443 if parsed.scheme == "https" else 80),
                                                    type=socket.SOCK_STREAM)}

    except socket.gaierror as exc:
        raise ValueError("Could not resolve the URL hostname.") from exc

    if not addresses:
        raise ValueError("The URL hostname has no valid address.")

    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise ValueError("Private and non-public network addresses are not allowed.")

    return url


class SafeRedirectHandler(HTTPRedirectHandler):
    """Validate every redirect destination before following it."""

    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        validate_public_url(new_url)
        return super().redirect_request(request, file_pointer, code, message, headers, new_url)

def register_tools(mcp):

    @mcp.tool()
    def web_search(query: str, max_results: int = 5) -> str:
        """
        Search the public web without an API key.
        Returns titles, summaries, and source URLs.
        Args:
            query: Search query.
            max_results: Number of results. Maximum 8.
        """

        query = str(query).strip()
        if not query:
            return "Error: Search query cannot be empty."
        
        if "\x00" in query:
            return "Error: Invalid search query."

        max_results = max(1, min(int(max_results), 8))

        try:
            search_results = DDGS(timeout=10).text(query, max_results=max_results)

            if not search_results:
                return "No web search results were returned."

            output = []

            for index, item in enumerate(search_results, start=1):

                title = item.get("title", "Untitled result")
                url = item.get("href") or item.get("url") or ""
                summary = item.get("body", "")

                output.append(f"{index}. {title}\nURL: {url}\nSummary: {summary}")

            return "\n\n".join(output)[:MAX_WEB_CHAR]

        except Exception:
            logger.exception("Web search failed.")
            return "Web search failed. The search provider may be temporarily unavailable."

    @mcp.tool()
    def fetch_webpage(url: str) -> str:
        """
        Fetch a public webpage and extract its main content.

        Returns readable Markdown with relevant links, tables,
        headings, and supported code formatting.
        """
        try:
            url = validate_public_url(url)
            request = Request(url,
                              headers={"User-Agent": "Mozilla/5.0 PelorusResearchBot/1.0",
                                        "Accept": "text/html,text/plain;q=0.9,*/*;q=0.5"})

            opener = build_opener(SafeRedirectHandler())
            with opener.open(request, timeout=12) as response:
                content_type = response.headers.get_content_type()

                if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
                    return "Error: Unsupported webpage content type."

                raw_content = response.read(MAX_WEB_CHAR * 8)
                charset = response.headers.get_content_charset() or "utf-8"
                html = raw_content.decode(charset, errors="replace")
                final_url = response.geturl()

            # no extraction for plain text
            if content_type == "text/plain":
                extracted_text = html.strip()
                title = urlsplit(final_url).hostname or "Text document"
            else:
                metadata = extract_metadata(html, default_url=final_url) # page metadata
                title = metadata.title if metadata and metadata.title else urlsplit(final_url).hostname or "Webpage"
                extracted_text = extract(html, url=final_url,
                                         output_format="markdown",
                                         favor_precision=True, # provides main content
                                         include_formatting=True,
                                         include_links=True,     # preserve structures
                                         include_tables=True,
                                         include_comments=False, # no comments
                                         deduplicate=True) # no duplicate content
                
            if not extracted_text or not extracted_text.strip():
                return (
                    "No readable main content could be extracted "
                    "from this webpage. The website may require "
                    "JavaScript rendering or a specialized extractor."
                )

            extracted_text = extracted_text.strip()
            return (
                f"Title: {title}\n"
                f"Source URL: {final_url}\n\n"
                f"{extracted_text[:MAX_WEB_CHAR]}"
            )
        except (ValueError, URLError, TimeoutError) as exc:
            logger.warning("Could not fetch webpage %s: %s", url, exc)
            return f"Error fetching webpage: {exc}"

        except Exception:
            logger.exception("Unexpected webpage extraction failure.")
            return "Webpage extraction failed due to an unexpected error."
        




        
