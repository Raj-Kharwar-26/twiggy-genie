import { useEffect, useRef, useState } from "react";

type Recognition = {
  start(): void;
  abort(): void;
  lang: string;
  interimResults: boolean;
  onresult: (e: { results: SpeechRecognitionResultList }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
};

type Reply = { words: string; approval: boolean };
type Phase = "idle" | "listening" | "thinking" | "speaking";

export function useVoiceChat(enabled: boolean, send: (text: string, lang: string) => Promise<Reply | undefined>) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("hi-IN");
  const session = useRef(0);
  const mic = useRef<Recognition | null>(null);
  const speaker = useRef<SpeechSynthesisUtterance | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const latest = useRef(send);
  useEffect(() => { latest.current = send; });

  function stop(reason = "") {
    session.current++;
    window.clearTimeout(timer.current);
    const current = mic.current;
    mic.current = null;
    current?.abort();
    if (speaker.current) {
      speaker.current = null;
      window.speechSynthesis.cancel();
    }
    setPhase("idle");
    setDraft("");
    setError(reason);
  }

  useEffect(() => {
    const onHide = () => { if (document.hidden) stop(); };
    document.addEventListener("visibilitychange", onHide);
    window.addEventListener("pagehide", stopOnExit);
    function stopOnExit() { stop(); }
    return () => {
      document.removeEventListener("visibilitychange", onHide);
      window.removeEventListener("pagehide", stopOnExit);
      stop();
    };
  }, [enabled]);

  function start(lang = language) {
    stop();
    if (!enabled || document.hidden) return;
    setLanguage(lang);
    const id = session.current;
    const w = window as Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };
    const Speech = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Speech) return stop("Voice input unavailable. Try Chrome or type here.");
    const Device = Speech;
    let silenceCount = 0;

    async function respond(text: string) {
      setPhase("thinking");
      setDraft("");
      const reply = await latest.current(text, lang);
      if (id !== session.current) return;
      if (!reply) return stop();
      if (!window.speechSynthesis || !window.SpeechSynthesisUtterance)
        return stop("Audio playback unavailable. Read the reply above.");
      const audio = new SpeechSynthesisUtterance(reply.words);
      audio.lang = lang;
      speaker.current = audio;
      setPhase("speaking");
      audio.onend = () => {
        if (speaker.current !== audio) return;
        speaker.current = null;
        if (reply.approval) return stop();
        timer.current = window.setTimeout(listen, 300);
      };
      audio.onerror = () => {
        if (speaker.current === audio) stop("Playback failed. Check your browser’s voice settings.");
      };
      window.speechSynthesis.speak(audio);
    }

    function listen() {
      if (id !== session.current || document.hidden) return;
      const device = new Device();
      mic.current = device;
      device.lang = lang;
      device.interimResults = true;
      setPhase("listening");
      setDraft("");
      device.onresult = ({results}) => {
        if (mic.current !== device) return;
        const words = Array.from(results, result => result[0].transcript).join(" ").trim();
        setDraft(words);
        if (!words || !Array.from(results).every(result => result.isFinal)) return;
        mic.current = null;
        device.abort();
        silenceCount = 0;
        if (words.length > 2000) return stop("Please try a shorter message.");
        void respond(words).catch(() => {
          if (session.current === id) stop("Voice interrupted. Tap the mic to retry.");
        });
      };
      const quiet = () => {
        if (mic.current !== device) return;
        mic.current = null;
        if (++silenceCount >= 3) return stop("Voice paused. Tap the mic to resume.");
        timer.current = window.setTimeout(listen, 400);
      };
      device.onend = quiet;
      device.onerror = ({error}) => {
        if (mic.current !== device) return;
        if (error === "no-speech") return quiet();
        stop(error === "not-allowed" || error === "service-not-allowed"
          ? "Microphone blocked. Allow access in site settings or type here."
          : error === "network" ? "Voice service unavailable. Check your connection."
          : "Couldn’t hear you. Check your microphone and try again.");
      };
      try { device.start(); } catch { stop("Couldn’t start the microphone. Try again."); }
    }
    listen();
  }

  return {phase, draft, error, start, stop, language, active: phase !== "idle"};
}

export function spokenReply(answer: string, dishes: string[], lang: string) {
  let line = answer;
  if (lang === "hi-IN") {
    line = line.replace("These fit your preferences.", "ये options आपके लिए हैं।")
      .replace("One match for you.", "एक option मिला है।")
      .replace("Which one would you like?", "आप कौन सा लेंगे?")
      .replace("Would you like something spicy or mild?", "तीखा या कम तीखा?")
      .replace("No matching dishes. Try a different dish or price.", "कोई डिश नहीं मिली। दूसरी डिश या बजट बताइए।")
      .replace("Okay, I haven’t made any changes.", "ठीक है, कोई बदलाव नहीं किया।")
      .replace(/I still couldn’t find a dessert up to ₹([\d,.]+)\. Would you like something spicy or mild instead\?/, "$1 रुपये तक भी मिठाई नहीं मिली। कुछ तीखा या कम तीखा दिखाऊँ?")
      .replace(/I still couldn’t find a dessert under ₹([\d,.]+)\. Would you like something spicy or mild instead\?/, "$1 रुपये से कम में भी मिठाई नहीं मिली। कुछ तीखा या कम तीखा दिखाऊँ?")
      .replace(/I couldn’t find a dessert up to ₹([\d,.]+) that fits your preferences. What budget should I try next\?/, "$1 रुपये तक मिठाई नहीं मिली। नया बजट बताइए।")
      .replace(/I couldn’t find a dessert under ₹([\d,.]+) that fits your preferences. What budget should I try next\?/, "$1 रुपये से कम में मिठाई नहीं मिली। नया बजट बताइए।");
  }
  return [line, ...dishes].join(" ").replace(/₹([\d,.]*\d)/g, lang === "hi-IN" ? "$1 रुपये" : "$1 rupees");
}
