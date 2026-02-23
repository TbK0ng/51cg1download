import m3u8
import requests
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import os
from concurrent.futures import ThreadPoolExecutor

def decrypt_segment(data, key, iv):
    if not key:
        return data
    
    # If IV is not provided, it's usually the segment sequence number
    # But in this file it is provided.
    if isinstance(iv, str):
        if iv.startswith('0x'):
            iv = bytes.fromhex(iv[2:])
        else:
            iv = bytes.fromhex(iv)
    
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
    decryptor = cipher.decryptor()
    return decryptor.update(data) + decryptor.finalize()

def download_segment(segment, key_data, index):
    try:
        response = requests.get(segment.uri, timeout=30)
        response.raise_for_status()
        encrypted_data = response.content
        
        iv = segment.key.iv if segment.key else None
        # Use segment index if IV is missing (standard HLS behavior)
        if not iv and segment.key:
            iv = index.to_bytes(16, byteorder='big')
            
        decrypted_data = decrypt_segment(encrypted_data, key_data, iv)
        return index, decrypted_data
    except Exception as e:
        print(f"Error downloading segment {index}: {e}")
        return index, None

def main():
    m3u8_file = 'aaa'
    output_file = 'output.mp4'
    
    print(f"Loading playlist from {m3u8_file}...")
    playlist = m3u8.load(m3u8_file)
    
    if not playlist.segments:
        print("No segments found in the playlist.")
        return

    # Get the key
    key_data = None
    if playlist.keys and playlist.keys[0]:
        key_uri = playlist.keys[0].uri
        print(f"Downloading key from {key_uri}...")
        key_response = requests.get(key_uri)
        key_response.raise_for_status()
        key_data = key_response.content
        print(f"Key downloaded (length: {len(key_data)})")

    segments = playlist.segments
    total_segments = len(segments)
    print(f"Found {total_segments} segments. Starting download...")

    # Download segments in parallel
    results = [None] * total_segments
    completed = 0
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(download_segment, segments[i], key_data, i): i for i in range(total_segments)}
        
        for future in futures:
            index, data = future.result()
            results[index] = data
            completed += 1
            if completed % 10 == 0 or completed == total_segments:
                print(f"Progress: {completed}/{total_segments} ({(completed/total_segments)*100:.1f}%)")

    print("Stitching segments together...")
    with open(output_file, 'wb') as f:
        for i in range(total_segments):
            if results[i]:
                f.write(results[i])
            else:
                print(f"Warning: Segment {i} is missing, video might be corrupted.")

    print(f"Done! Saved to {output_file}")

if __name__ == "__main__":
    main()
