from flask import Flask, request, Response
import requests
import json
import io

app = Flask(__name__)

CORS = {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
    'Pragma': 'no-cache',
    'Expires': '0'
}

def json_response(data, status=200):
    return Response(
        json.dumps(data, indent=2),
        status=status,
        headers={'Content-Type': 'application/json', **CORS}
    )

def get_video_metadata(video_url):
    api_base = "https://api.vidvaults.com/api/v1"
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 16; SM-A556E Build/BP2A.250605.031.A3) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.7680.177 Mobile Safari/537.36",
        "Accept": "*/*",
        "Origin": "https://www.vidvaults.com",
        "Referer": "https://www.vidvaults.com/",
    }
    try:
        metadata_url = f"{api_base}/instant/metadata?url={video_url}"
        response = requests.get(metadata_url, headers=headers, timeout=15)
        response.raise_for_status()
        metadata = response.json()
        title = metadata.get('data', {}).get('title', 'video')
        return title
    except Exception as e:
        raise Exception(f"Metadata error: {str(e)}")

def get_download_url(video_url, format_type):
    api_base = "https://api.vidvaults.com/api/v1"
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 16; SM-A556E Build/BP2A.250605.031.A3) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.7680.177 Mobile Safari/537.36",
        "Accept": "text/event-stream",
        "Origin": "https://www.vidvaults.com",
        "Referer": "https://www.vidvaults.com/",
        "Cache-Control": "no-cache"
    }
    audio_only = 'true' if format_type == 'mp3' else 'false'
    progress_url = f"{api_base}/download/video-progress?url={video_url}&quality=medium&format={format_type}&audioOnly={audio_only}&includeThumbnail=false"

    try:
        with requests.get(progress_url, headers=headers, stream=True, timeout=30) as r:
            for line in r.iter_lines():
                if line:
                    decoded_line = line.decode('utf-8')
                    if decoded_line.startswith('data: '):
                        try:
                            data = json.loads(decoded_line[6:])
                            status = data.get('status')
                            if status == 'complete':
                                if 'data' in data and 'downloadUrl' in data['data']:
                                    return data['data']['downloadUrl']
                                elif 'downloadUrl' in data:
                                    return data['downloadUrl']
                            elif status == 'error':
                                raise Exception(data.get('message', 'Download error'))
                        except json.JSONDecodeError:
                            continue
        raise Exception("No download URL found")
    except Exception as e:
        raise Exception(f"Download error: {str(e)}")

def upload_to_litterbox(file_data, filename):
    try:
        response = requests.post(
            "https://litterbox.catbox.moe/resources/internals/api.php",
            data={"reqtype": "fileupload", "time": "1h"},
            files={"fileToUpload": (filename, file_data)},
            timeout=30
        )
        response.raise_for_status()
        url = response.text.strip()
        if url.startswith("https://"):
            return url
        raise Exception("Invalid response from litterbox")
    except Exception as e:
        raise Exception(f"Upload error: {str(e)}")

def download_and_upload(video_url, format_type):
    title = get_video_metadata(video_url)
    download_url = get_download_url(video_url, format_type)

    file_response = requests.get(download_url, stream=True, timeout=30)
    file_response.raise_for_status()

    file_data = io.BytesIO()
    for chunk in file_response.iter_content(chunk_size=8192):
        file_data.write(chunk)
    file_data.seek(0)

    safe_title = "".join([c for c in title if c.isalnum() or c in (' ', '.', '_')]).rstrip()
    filename = f"{safe_title}.{format_type}"

    litterbox_url = upload_to_litterbox(file_data, filename)
    return title, litterbox_url

@app.route('/mp3', methods=['GET', 'OPTIONS'])
def download_mp3():
    if request.method == 'OPTIONS':
        return '', 204, CORS

    url = request.args.get('url')
    if not url or not url.strip():
        return json_response({"success": False, "message": "Invalid or missing YouTube URL"}, 400)
    if "youtube.com" not in url.lower() and "youtu.be" not in url.lower():
        return json_response({"success": False, "message": "Invalid YouTube URL"}, 400)

    try:
        title, litterbox_url = download_and_upload(url, 'mp3')
        return json_response({
            "success": True,
            "title": title,
            "format": "MP3",
            "audio_url": litterbox_url
        }, 200)
    except Exception as e:
        return json_response({"success": False, "message": str(e)}, 400)

@app.route('/mp4', methods=['GET', 'OPTIONS'])
def download_mp4():
    if request.method == 'OPTIONS':
        return '', 204, CORS

    url = request.args.get('url')
    if not url or not url.strip():
        return json_response({"success": False, "message": "Invalid or missing YouTube URL"}, 400)
    if "youtube.com" not in url.lower() and "youtu.be" not in url.lower():
        return json_response({"success": False, "message": "Invalid YouTube URL"}, 400)

    try:
        title, litterbox_url = download_and_upload(url, 'mp4')
        return json_response({
            "success": True,
            "title": title,
            "format": "MP4",
            "video_url": litterbox_url
        }, 200)
    except Exception as e:
        return json_response({"success": False, "message": str(e)}, 400)

@app.route('/', methods=['GET'])
def index():
    return json_response({
        "service": "YouTube Downloader API",
        "endpoints": {
            "/mp3": "/mp3?url=YOUTUBE_URL",
            "/mp4": "/mp4?url=YOUTUBE_URL"
        }
    }, 200)

@app.errorhandler(404)
def not_found(e):
    return json_response({"success": False, "message": "Endpoint not found. Use /mp3 or /mp4"}, 404)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
