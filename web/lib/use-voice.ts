"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

// The part of the browser's speech recognition we use. TypeScript has no types
// for it yet.
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: (event: { results: SpeechRecognitionResultList }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start(): void;
  stop(): void;
  abort(): void;
};

declare global {
  interface Window {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  }
}

export type Language = "en-IN" | "hi-IN";

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it for this site first.",
  "audio-capture": "No microphone was found.",
  "no-speech": "I did not hear anything. Tap the mic and try again.",
  network: "Voice needs an internet connection.",
};
const OTHER_PROBLEM = "Voice did not work. Type it instead.";

const neverChanges = () => () => {};

// False on the server and in the first render, then the browser's real answer.
function useSupport(check: () => boolean) {
  return useSyncExternalStore(neverChanges, check, () => false);
}

// Talking and listening. Only one of the two happens at a time, so Genie never
// hears its own question and answers it.
export function useVoice() {
  const mic = useRef<Recognition | null>(null);
  const [transcript, setTranscript] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A ref as well, because an answer that is already on its way must see a
  // change made while it was being written.
  const wantsSpeech = useRef(false);
  const [readsAloud, setReadsAloud] = useState(false);

  const canListen = useSupport(
    () => "SpeechRecognition" in window || "webkitSpeechRecognition" in window,
  );
  const canSpeak = useSupport(() => "speechSynthesis" in window);

  useEffect(
    () => () => {
      mic.current?.abort();
      window.speechSynthesis?.cancel();
      // An answer can still arrive after the person has left the chat.
      wantsSpeech.current = false;
    },
    [],
  );

  function listen(language: Language, onHeard: (text: string) => void) {
    const Recognizer =
      window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognizer) return;
    quiet();
    setTranscript("");

    const started = new Recognizer();
    let heard = "";
    started.lang = language;
    started.interimResults = true;
    started.onresult = ({ results }) => {
      const words = Array.from(results, (result) => result[0].transcript);
      setTranscript(words.join(""));
      if (results[results.length - 1].isFinal) heard = words.join("").trim();
    };
    started.onerror = (event) => {
      // That one is our own doing, in quiet().
      if (event.error === "aborted") return;
      setError(PROBLEMS[event.error] ?? OTHER_PROBLEM);
    };
    started.onend = () => {
      // Someone called quiet() or listen() in the meantime.
      if (mic.current !== started) return;
      mic.current = null;
      setTranscript(null);
      if (heard) onHeard(heard);
    };
    started.start();
    mic.current = started;
  }

  // Ends the sentence now and sends what was heard so far.
  function finish() {
    mic.current?.stop();
  }

  // Drops whatever is being heard or said, and what went wrong with it.
  function quiet() {
    const listening = mic.current;
    mic.current = null;
    listening?.abort();
    setTranscript(null);
    setError(null);
    window.speechSynthesis?.cancel();
  }

  function speak(text: string) {
    if (!wantsSpeech.current) return;
    quiet();
    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    window.speechSynthesis.speak(speech);
  }

  function toggleReadsAloud() {
    wantsSpeech.current = !wantsSpeech.current;
    setReadsAloud(wantsSpeech.current);
    // iPhones only allow sound that starts with a tap, so say something now.
    if (wantsSpeech.current) speak("I will read my answers aloud.");
    else window.speechSynthesis.cancel();
  }

  return {
    canListen,
    canSpeak,
    transcript,
    readsAloud,
    error,
    listen,
    finish,
    quiet,
    speak,
    toggleReadsAloud,
  };
}
