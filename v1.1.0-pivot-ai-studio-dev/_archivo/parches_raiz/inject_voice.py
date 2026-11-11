import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

voice_logic = """
// --- Voice Input Logic ---
let mediaRecorder;
let audioChunks = [];
let isRecording = false;

const voiceBtn = document.getElementById('voice-input-btn');
if (voiceBtn) {
    voiceBtn.addEventListener('click', async () => {
        if (!isRecording) {
            try {
                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                mediaRecorder = new MediaRecorder(stream);
                
                mediaRecorder.ondataavailable = (event) => {
                    if (event.data.size > 0) {
                        audioChunks.push(event.data);
                    }
                };

                mediaRecorder.onstop = async () => {
                    voiceBtn.style.color = '';
                    voiceBtn.style.animation = '';
                    
                    const promptInput = document.getElementById('prompt-input');
                    const oldPlaceholder = promptInput.placeholder;
                    promptInput.placeholder = "Transcribiendo audio (Whisper)...";
                    
                    const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                    audioChunks = [];
                    
                    const buffer = await audioBlob.arrayBuffer();
                    const uint8Array = new Uint8Array(buffer);
                    
                    const extPath = csInterface.getSystemPath(SystemPath.EXTENSION);
                    const realExtPath = fs.realpathSync(extPath);
                    const audioPath = path.join(realExtPath, '..', 'temp_voice.webm');
                    
                    fs.writeFileSync(audioPath, uint8Array);
                    
                    const pyPath = path.join(realExtPath, '..', 'transcribe.py');
                    const pyProc = spawn('python', ['-u', pyPath, audioPath], {
                        cwd: path.join(realExtPath, '..'),
                        env: { ...process.env, PATH: process.env.PATH + ';' + path.join(realExtPath, '..') }
                    });
                    
                    let transcript = '';
                    pyProc.stdout.on('data', (data) => {
                        transcript += data.toString();
                    });
                    
                    pyProc.on('close', (code) => {
                        promptInput.placeholder = oldPlaceholder;
                        if (transcript.trim()) {
                            promptInput.value = transcript.trim();
                            handleSend();
                        }
                        try {
                            fs.unlinkSync(audioPath);
                        } catch(e){}
                    });
                };

                mediaRecorder.start();
                isRecording = true;
                
                voiceBtn.style.color = '#ff4444';
                if (!document.getElementById('mic-pulse-style')) {
                    const style = document.createElement('style');
                    style.id = 'mic-pulse-style';
                    style.innerHTML = `@keyframes pulseRed { 0% { opacity: 1; } 50% { opacity: 0.4; } 100% { opacity: 1; } }`;
                    document.head.appendChild(style);
                }
                voiceBtn.style.animation = 'pulseRed 1.5s infinite';

            } catch (err) {
                console.error("Error al acceder al micrófono:", err);
                alert("No se pudo acceder al micrófono para dictado por voz.");
            }
        } else {
            if (mediaRecorder && mediaRecorder.state !== 'inactive') {
                mediaRecorder.stop();
                mediaRecorder.stream.getTracks().forEach(track => track.stop());
            }
            isRecording = false;
        }
    });
}

sendBtn.addEventListener('click', handleSend);"""

text = text.replace("sendBtn.addEventListener('click', handleSend);", voice_logic)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Injected Voice Input Logic!")

