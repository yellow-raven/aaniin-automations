"""
Rate limiter for Katana API requests.

Implements throttling to respect the 60 requests per 60 seconds limit.
Handles 429 errors with retry logic using the Retry-After header.
"""

import time
from typing import Optional
from collections import deque
import requests


class KatanaRateLimiter:
    """
    Rate limiter for Katana API requests.
    
    Enforces a maximum of 60 requests per 60 seconds (1 request per second on average).
    Handles 429 errors with retry logic.
    """
    
    def __init__(self, max_requests: int = 60, time_window: int = 60):
        """
        Initialize rate limiter.
        
        Args:
            max_requests: Maximum number of requests allowed in time_window
            time_window: Time window in seconds
        """
        self.max_requests = max_requests
        self.time_window = time_window
        self.request_times = deque()  # Track request timestamps
        self.min_interval = time_window / max_requests  # Minimum time between requests
        
    def wait_if_needed(self):
        """
        Wait if necessary to respect rate limits.
        Removes old request timestamps outside the time window.
        """
        now = time.time()
        
        # Remove timestamps outside the time window
        while self.request_times and (now - self.request_times[0]) > self.time_window:
            self.request_times.popleft()
        
        # If we're at the limit, wait until the oldest request expires
        if len(self.request_times) >= self.max_requests:
            oldest_time = self.request_times[0]
            wait_time = self.time_window - (now - oldest_time) + 0.1  # Add small buffer
            if wait_time > 0:
                print(f"  Rate limit: waiting {wait_time:.1f}s before next request...")
                time.sleep(wait_time)
                now = time.time()
                # Clean up again after waiting
                while self.request_times and (now - self.request_times[0]) > self.time_window:
                    self.request_times.popleft()
        
        # Ensure minimum interval between requests
        if self.request_times:
            last_time = self.request_times[-1]
            elapsed = now - last_time
            if elapsed < self.min_interval:
                wait_time = self.min_interval - elapsed
                time.sleep(wait_time)
                now = time.time()
        
        # Record this request
        self.request_times.append(now)
    
    def handle_rate_limit_response(self, response: requests.Response) -> Optional[float]:
        """
        Check response for rate limit information and handle 429 errors.
        
        Args:
            response: Response object from requests library
            
        Returns:
            Retry-After value in seconds if 429 error, None otherwise
        """
        # Check for 429 Too Many Requests
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    wait_seconds = float(retry_after)
                    print(f"  Rate limit exceeded (429). Waiting {wait_seconds}s as specified by Retry-After header...")
                    return wait_seconds
                except (ValueError, TypeError):
                    pass
            
            # Default wait time if Retry-After not provided
            default_wait = 60.0  # Wait 60 seconds by default
            print(f"  Rate limit exceeded (429). Waiting {default_wait}s (default)...")
            return default_wait
        
        # Check rate limit headers for proactive throttling
        remaining = response.headers.get("X-Ratelimit-Remaining")
        if remaining:
            try:
                remaining_count = int(remaining)
                if remaining_count < 10:  # If less than 10 requests remaining, slow down
                    # Increase minimum interval slightly
                    extra_wait = (10 - remaining_count) * 0.1
                    if extra_wait > 0:
                        time.sleep(extra_wait)
            except (ValueError, TypeError):
                pass
        
        return None


# Global rate limiter instance
_rate_limiter = KatanaRateLimiter()


def get_rate_limiter() -> KatanaRateLimiter:
    """Get the global rate limiter instance."""
    return _rate_limiter


def make_rate_limited_request(
    method: str,
    url: str,
    headers: dict,
    max_retries: int = 3,
    **kwargs
) -> requests.Response:
    """
    Make a rate-limited HTTP request to Katana API.
    
    Args:
        method: HTTP method (get, post, patch, etc.)
        url: Request URL
        headers: Request headers
        max_retries: Maximum number of retries for 429 errors
        **kwargs: Additional arguments to pass to requests method
        
    Returns:
        Response object
        
    Raises:
        requests.exceptions.RequestException: If request fails after retries
    """
    rate_limiter = get_rate_limiter()
    
    for attempt in range(max_retries + 1):
        # Wait if needed to respect rate limits
        rate_limiter.wait_if_needed()
        
        # Make the request
        response = requests.request(method, url, headers=headers, timeout=30, **kwargs)
        
        # Check for rate limit errors
        retry_after = rate_limiter.handle_rate_limit_response(response)
        
        if retry_after is not None:
            # Rate limit exceeded, wait and retry
            if attempt < max_retries:
                time.sleep(retry_after)
                continue
            else:
                # Out of retries, raise the error
                response.raise_for_status()
                return response
        
        # If not a rate limit error, check for other HTTP errors
        if response.status_code >= 400:
            response.raise_for_status()
        
        return response
    
    # Should not reach here, but just in case (should never happen)
    raise requests.exceptions.RequestException("Rate limit retries exhausted")

