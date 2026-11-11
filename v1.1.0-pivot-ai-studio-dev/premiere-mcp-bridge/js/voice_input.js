/**
 * Voice Input Module for IA Studio
 * Uses Web Speech API (built into CEP/Chromium) for speech-to-text.
 * Falls back gracefully if not available.
 * This file is completely independent and does NOT modify any existing functionality.
 */

(function() {
    'use strict';

    const voiceBtn = document.getElementById('voice-input-btn');
    const promptInput = document.getElementById('prompt-input');
    
    if (!voiceBtn || !promptInput) return;

    // Check for Web Speech API (available in CEP's Chromium engine)
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
        voiceBtn.title = 'Reconocimiento de voz no disponible';
        voiceBtn.style.opacity = '0.4';
        return;
    }

    let recognition = null;
    let isRecording = false;

    function startRecording() {
        recognition = new SpeechRecognition();
        recognition.lang = 'es-ES';
        recognition.continuous = true;
        recognition.interimResults = true;

        let finalTranscript = '';

        recognition.onstart = () => {
            isRecording = true;
            voiceBtn.style.backgroundColor = '#e51400';
            voiceBtn.style.color = '#fff';
            voiceBtn.style.borderRadius = '50%';
            voiceBtn.style.boxShadow = '0 0 12px rgba(229, 20, 0, 0.6)';
            voiceBtn.title = 'Grabando... Clic para detener';
        };

        recognition.onresult = (event) => {
            let interimTranscript = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    finalTranscript += transcript + ' ';
                } else {
                    interimTranscript = transcript;
                }
            }
            // Show live transcription in the input
            promptInput.value = finalTranscript + interimTranscript;
            promptInput.dispatchEvent(new Event('input'));
        };

        recognition.onerror = (event) => {
            console.error('Speech recognition error:', event.error);
            stopRecording();
        };

        recognition.onend = () => {
            if (isRecording) {
                // Auto-restart if user hasn't manually stopped
                try { recognition.start(); } catch(e) { stopRecording(); }
            }
        };

        recognition.start();
    }

    function stopRecording() {
        isRecording = false;
        if (recognition) {
            try { recognition.stop(); } catch(e) {}
            recognition = null;
        }
        voiceBtn.style.backgroundColor = '';
        voiceBtn.style.color = '';
        voiceBtn.style.boxShadow = '';
        voiceBtn.title = 'Hablar a la IA';
    }

    voiceBtn.addEventListener('click', () => {
        if (isRecording) {
            stopRecording();
        } else {
            startRecording();
        }
    });

})();
