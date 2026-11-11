import os
import urllib.request
import zipfile

def download_ffmpeg():
    url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
    zip_path = "ffmpeg.zip"
    
    if not os.path.exists("ffmpeg.exe"):
        print("Downloading FFmpeg...")
        urllib.request.urlretrieve(url, zip_path)
        print("Extracting FFmpeg...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Extract just ffmpeg.exe
            for info in zip_ref.infolist():
                if info.filename.endswith("ffmpeg.exe"):
                    info.filename = "ffmpeg.exe"
                    zip_ref.extract(info, ".")
        os.remove(zip_path)
        print("FFmpeg downloaded and extracted.")
    else:
        print("FFmpeg already exists.")

if __name__ == "__main__":
    download_ffmpeg()

