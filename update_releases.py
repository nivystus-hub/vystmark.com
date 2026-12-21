"""
Vyst Mark — Auto-update releases from Spotify and YouTube.
Runs via GitHub Actions on a daily schedule.
Outputs data.json which the website loads dynamically.
"""

import requests
import json
import os
from datetime import datetime

SPOTIFY_ARTIST_ID = "2j5AwRGmCBaLSXYXtuQEfP"
YOUTUBE_CHANNEL_HANDLE = "@VystMark"


def get_spotify_token():
    """Get Spotify access token using client credentials flow."""
    client_id = os.environ.get("SPOTIFY_CLIENT_ID")
    client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("Warning: Spotify credentials not set, skipping Spotify data")
        return None

    response = requests.post(
        "https://accounts.spotify.com/api/token",
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
    )
    response.raise_for_status()
    return response.json()["access_token"]


def get_spotify_releases(token):
    """Fetch all releases from Spotify."""
    if not token:
        return []

    headers = {"Authorization": f"Bearer {token}"}
    releases = []
    url = f"https://api.spotify.com/v1/artists/{SPOTIFY_ARTIST_ID}/albums"
    params = {"include_groups": "album,single", "limit": 10}

    while url:
        response = requests.get(url, headers=headers, params=params)
        if response.status_code != 200:
            print(f"  Spotify API error {response.status_code}: {response.text[:500]}")
            # Retry without include_groups if 400 error
            if response.status_code == 400 and "include_groups" in str(params):
                print("  Retrying without include_groups...")
                params = {"limit": 10}
                response = requests.get(url, headers=headers, params=params)
                if response.status_code != 200:
                    print(f"  Retry also failed: {response.status_code}: {response.text[:500]}")
                    return []
            else:
                response.raise_for_status()
        data = response.json()

        for album in data["items"]:
            releases.append(
                {
                    "name": album["name"],
                    "type": album["album_type"].capitalize(),
                    "release_date": album["release_date"],
                    "total_tracks": album["total_tracks"],
                    "image": album["images"][0]["url"] if album["images"] else None,
                    "spotify_url": album["external_urls"]["spotify"],
                    "id": album["id"],
                }
            )

        url = data.get("next")
        params = {}  # Next URL includes params already

    # Sort by release date, newest first
    releases.sort(key=lambda x: x["release_date"], reverse=True)
    return releases


def get_youtube_videos():
    """Fetch recent videos from YouTube channel."""
    api_key = os.environ.get("YOUTUBE_API_KEY")
    if not api_key:
        print("Warning: YouTube API key not set, skipping YouTube data")
        return []

    # Resolve channel handle to ID
    response = requests.get(
        "https://www.googleapis.com/youtube/v3/channels",
        params={
            "part": "id",
            "forHandle": YOUTUBE_CHANNEL_HANDLE,
            "key": api_key,
        },
    )
    response.raise_for_status()
    channels = response.json().get("items", [])
    if not channels:
        print(f"Channel not found for handle {YOUTUBE_CHANNEL_HANDLE}")
        return []

    channel_id = channels[0]["id"]

    # Get latest videos
    response = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params={
            "part": "snippet",
            "channelId": channel_id,
            "type": "video",
            "order": "date",
            "maxResults": 12,
            "key": api_key,
        },
    )
    response.raise_for_status()

    videos = []
    for item in response.json().get("items", []):
        video_id = item["id"]["videoId"]
        snippet = item["snippet"]
        videos.append(
            {
                "id": video_id,
                "title": snippet["title"],
                "thumbnail": f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",
                "thumbnail_hq": f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg",
                "published": snippet["publishedAt"],
                "url": f"https://www.youtube.com/watch?v={video_id}",
            }
        )

    return videos


def main():
    # Load existing data to preserve if one API fails
    existing = {}
    if os.path.exists("data.json"):
        with open("data.json") as f:
            existing = json.load(f)

    print("Fetching Spotify releases...")
    try:
        spotify_token = get_spotify_token()
        releases = get_spotify_releases(spotify_token)
        print(f"  Found {len(releases)} releases")
    except Exception as e:
        print(f"  Spotify error: {e}")
        releases = existing.get("releases", [])

    print("Fetching YouTube videos...")
    try:
        videos = get_youtube_videos()
        print(f"  Found {len(videos)} videos")
    except Exception as e:
        print(f"  YouTube error: {e}")
        videos = existing.get("videos", [])

    data = {
        "last_updated": datetime.utcnow().isoformat() + "Z",
        "spotify_artist_id": SPOTIFY_ARTIST_ID,
        "spotify_artist_url": f"https://open.spotify.com/artist/{SPOTIFY_ARTIST_ID}",
        "youtube_channel": f"https://www.youtube.com/{YOUTUBE_CHANNEL_HANDLE}",
        "releases": releases,
        "videos": videos,
    }

    with open("data.json", "w") as f:
        json.dump(data, f, indent=2)

    print(f"data.json updated — {len(releases)} releases, {len(videos)} videos")


if __name__ == "__main__":
    main()
