import { useState, useEffect, useRef } from "react";

const API = "http://localhost:8000";

function genSession() {
  return Math.random().toString(36).slice(2, 10);
}

const SendIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>
  </svg>
);

const ClipIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 17.93 8.83l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>
  </svg>
);

function Bubble({ msg }) {
  const isUser = msg.role === "user";
  return (
    <div style={{
      display: "flex",
      justifyContent: isUser ? "flex-end" : "flex-start",
      marginBottom: "14px",
      animation: "fadeUp 0.3s ease both",
    }}>
      {!isUser && (
        <div style={{
          width: 32, height: 32, borderRadius: "50%",
          background: "linear-gradient(135deg, #6b3fa0, #9b6fd4)",
          display: "flex", alignItems: "center", justifyContent: "center",
          color: "#fff", fontSize: 12, fontWeight: 700,
          flexShrink: 0, marginRight: 10, marginTop: 2,
          boxShadow: "0 2px 8px #6b3fa055",
        }}>AI</div>
      )}
      <div style={{ maxWidth: "74%" }}>
        {msg.imageUrl && (
          <img
            src={msg.imageUrl}
            alt="leaf"
            style={{
              maxWidth: 220, maxHeight: 220, borderRadius: 12,
              marginBottom: 8, display: "block",
              border: "1px solid rgba(155,111,212,0.25)",
            }}
          />
        )}
        <div style={{
          padding: "11px 16px",
          borderRadius: isUser ? "18px 18px 4px 18px" : "4px 18px 18px 18px",
          background: isUser
            ? "linear-gradient(135deg, #6b3fa0, #9b6fd4)"
            : "rgba(255,255,255,0.06)",
          border: isUser ? "none" : "1px solid rgba(180,140,255,0.15)",
          color: "#f0e8ff",
          fontSize: 14,
          lineHeight: 1.65,
          backdropFilter: isUser ? "none" : "blur(8px)",
          boxShadow: isUser
            ? "0 4px 14px rgba(107,63,160,0.35)"
            : "0 2px 12px rgba(0,0,0,0.25)",
          whiteSpace: "pre-wrap",
        }}>
          {msg.text}
        </div>
      </div>
    </div>
  );
}

function TypingDots() {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
      <div style={{
        width: 32, height: 32, borderRadius: "50%",
        background: "linear-gradient(135deg, #6b3fa0, #9b6fd4)",
        display: "flex", alignItems: "center", justifyContent: "center",
        color: "#fff", fontSize: 12, fontWeight: 700, flexShrink: 0,
      }}>AI</div>
      <div style={{
        padding: "11px 18px",
        borderRadius: "4px 18px 18px 18px",
        background: "rgba(255,255,255,0.06)",
        border: "1px solid rgba(180,140,255,0.15)",
        display: "flex", gap: 5, alignItems: "center",
      }}>
        {[0,1,2].map(i => (
          <span key={i} style={{
            width: 7, height: 7, borderRadius: "50%",
            background: "#9b6fd4",
            display: "inline-block",
            animation: `bounce 1.2s ease ${i * 0.2}s infinite`,
          }}/>
        ))}
      </div>
    </div>
  );
}

const SUGGESTIONS = [
  "What crops grow in pH 6.0 to 7.0?",
  "Best crops for sandy loam soil in Kharif season?",
  "What can I grow at 30C with 70% humidity?",
  "Crops suitable for low rainfall areas?",
];

export default function App() {
  const [chat, setChat]   = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [sessionId] = useState(genSession);
  const [selectedImage, setSelectedImage] = useState(null);
  const bottomRef = useRef(null);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat, loading]);

  const ask = async (question) => {
    const q = (question || input).trim();
    if (!q || loading) return;
    setInput("");
    setChat(prev => [...prev, { role: "user", text: q }]);
    setLoading(true);
    try {
      const res = await fetch(`${API}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, session_id: sessionId }),
      });
      const data = await res.json();
      setChat(prev => [...prev, { role: "bot", text: data.answer }]);
    } catch {
      setChat(prev => [...prev, { role: "bot", text: "Could not reach the server. Make sure the backend is running on port 8000." }]);
    }
    setLoading(false);
  };

  const analyzeImage = async () => {
    if (!selectedImage || loading) return;

    const previewUrl = URL.createObjectURL(selectedImage);
    setChat(prev => [...prev, {
      role: "user",
      text: "Please diagnose this leaf.",
      imageUrl: previewUrl,
    }]);
    setLoading(true);

    const fd = new FormData();
    fd.append("file", selectedImage);
    fd.append("session_id", sessionId);

    try {
      const res = await fetch(`${API}/analyze`, { method: "POST", body: fd });
      if (!res.ok) throw new Error("Analysis failed");
      const data = await res.json();

      const formatted =
        `Plant: ${data.plant}\n` +
        `Disease: ${data.disease}\n` +
        `Confidence: ${data.confidence}\n` +
        `Symptoms: ${data.symptoms}\n\n` +
        `${data.treatment}`;

      setChat(prev => [...prev, { role: "bot", text: formatted }]);
    } catch {
      setChat(prev => [...prev, { role: "bot", text: "Could not analyze the image. Make sure the backend is running on port 8000." }]);
    }

    setSelectedImage(null);
    setLoading(false);
  };

  const handleKey = e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); }
  };

  const isEmpty = chat.length === 0;

  return (
    <>
      <style>{`
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { background: #1a0a2e; }
        @keyframes fadeUp {
          from { opacity: 0; transform: translateY(10px); }
          to   { opacity: 1; transform: translateY(0); }
        }
        @keyframes bounce {
          0%, 80%, 100% { transform: translateY(0); }
          40% { transform: translateY(-6px); }
        }
        textarea:focus { outline: none; border-color: rgba(180,140,255,0.55) !important; }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: rgba(155,111,212,0.35); border-radius: 4px; }
      `}</style>

      <div style={{
        height: "100dvh",
        display: "flex",
        flexDirection: "column",
        background: "radial-gradient(ellipse at top, #2d1b4e 0%, #1a0a2e 60%)",
        color: "#f0e8ff",
        fontFamily: "'Segoe UI', Arial, sans-serif",
        position: "relative",
        overflow: "hidden",
      }}>

        <header style={{
          display: "flex", alignItems: "center", justifyContent: "center",
          padding: "16px 24px",
          borderBottom: "1px solid rgba(155,111,212,0.2)",
          background: "rgba(26,10,46,0.85)",
          backdropFilter: "blur(12px)",
          flexShrink: 0,
          zIndex: 10,
        }}>
          <div style={{ fontWeight: 700, fontSize: 18, letterSpacing: 0.3, color: "#e8d5ff" }}>
            MTwinz Crop Advisor
          </div>
        </header>

        <div style={{
          flex: 1, overflowY: "auto",
          padding: "24px",
          display: "flex", flexDirection: "column",
        }}>
          {isEmpty ? (
            <div style={{
              flex: 1, display: "flex", flexDirection: "column",
              alignItems: "center", justifyContent: "center",
              gap: 32, paddingBottom: 40,
              animation: "fadeUp 0.5s ease",
            }}>
              <div style={{ textAlign: "center" }}>
                <h1 style={{
                  fontSize: 26, fontWeight: 700, color: "#e8d5ff",
                  marginBottom: 8, letterSpacing: -0.3,
                }}>Ask Your Crop Advisor</h1>
                <p style={{ fontSize: 14, color: "#b89fd8", maxWidth: 380, lineHeight: 1.7 }}>
                  Ask about soil conditions or upload a leaf image for disease diagnosis.
                </p>
              </div>

              <div style={{
                display: "grid", gridTemplateColumns: "1fr 1fr",
                gap: 10, width: "100%", maxWidth: 560,
              }}>
                {SUGGESTIONS.map((s, i) => (
                  <button key={i} onClick={() => ask(s)} style={{
                    padding: "12px 16px", textAlign: "left",
                    background: "rgba(255,255,255,0.04)",
                    border: "1px solid rgba(155,111,212,0.25)",
                    borderRadius: 12, color: "#c9a8f0",
                    cursor: "pointer", fontSize: 13, lineHeight: 1.5,
                    transition: "all 0.2s",
                    fontFamily: "inherit",
                  }}
                    onMouseEnter={e => e.target.style.background = "rgba(155,111,212,0.12)"}
                    onMouseLeave={e => e.target.style.background = "rgba(255,255,255,0.04)"}
                  >{s}</button>
                ))}
              </div>
            </div>
          ) : (
            <div style={{ maxWidth: 720, width: "100%", margin: "0 auto" }}>
              {chat.map((msg, i) => <Bubble key={i} msg={msg}/>)}
              {loading && <TypingDots/>}
              <div ref={bottomRef}/>
            </div>
          )}
        </div>

        <div style={{
          padding: "16px 24px 20px",
          borderTop: "1px solid rgba(155,111,212,0.15)",
          background: "rgba(26,10,46,0.9)",
          backdropFilter: "blur(12px)",
          flexShrink: 0,
        }}>
          {selectedImage && (
            <div style={{
              maxWidth: 720, margin: "0 auto 10px", padding: "10px 14px",
              background: "rgba(155,111,212,0.1)",
              border: "1px solid rgba(155,111,212,0.3)",
              borderRadius: 12,
              display: "flex", alignItems: "center", gap: 12,
            }}>
              <img
                src={URL.createObjectURL(selectedImage)}
                alt="preview"
                style={{ width: 50, height: 50, objectFit: "cover", borderRadius: 8 }}
              />
              <span style={{ flex: 1, fontSize: 13, color: "#c9a8f0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {selectedImage.name}
              </span>
              <button onClick={analyzeImage} disabled={loading} style={{
                padding: "8px 16px",
                background: "linear-gradient(135deg, #6b3fa0, #9b6fd4)",
                color: "#fff", border: "none", borderRadius: 8,
                cursor: loading ? "default" : "pointer",
                fontSize: 13, fontWeight: 500,
              }}>
                {loading ? "Analyzing..." : "Analyze"}
              </button>
              <button onClick={() => setSelectedImage(null)} style={{
                background: "none", border: "none", color: "#b89fd8",
                cursor: "pointer", fontSize: 18, padding: "0 4px",
              }}>x</button>
            </div>
          )}

          <div style={{
            maxWidth: 720, margin: "0 auto",
            display: "flex", gap: 10, alignItems: "flex-end",
          }}>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg"
              hidden
              onChange={e => setSelectedImage(e.target.files[0])}
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={loading}
              title="Upload leaf image"
              style={{
                width: 46, height: 46, flexShrink: 0,
                background: "rgba(255,255,255,0.07)",
                border: "1px solid rgba(155,111,212,0.3)",
                borderRadius: 12, color: "#c9a8f0",
                cursor: loading ? "default" : "pointer",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}
            >
              <ClipIcon/>
            </button>

            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={e => {
                setInput(e.target.value);
                e.target.style.height = "auto";
                e.target.style.height = Math.min(e.target.scrollHeight, 120) + "px";
              }}
              onKeyDown={handleKey}
              placeholder="Ask a crop question or upload a leaf image..."
              style={{
                flex: 1, resize: "none", overflow: "hidden",
                padding: "12px 16px",
                background: "rgba(255,255,255,0.06)",
                border: "1px solid rgba(155,111,212,0.3)",
                borderRadius: 14, color: "#f0e8ff",
                fontSize: 14, lineHeight: 1.5,
                fontFamily: "inherit",
                transition: "border-color 0.2s",
              }}
            />
            <button
              onClick={() => ask()}
              disabled={!input.trim() || loading}
              style={{
                width: 46, height: 46, flexShrink: 0,
                background: input.trim() && !loading
                  ? "linear-gradient(135deg, #6b3fa0, #9b6fd4)"
                  : "rgba(255,255,255,0.07)",
                border: "none", borderRadius: 12,
                color: input.trim() && !loading ? "#fff" : "#6b4fa0",
                cursor: input.trim() && !loading ? "pointer" : "default",
                display: "flex", alignItems: "center", justifyContent: "center",
                transition: "all 0.25s",
                boxShadow: input.trim() && !loading ? "0 4px 14px rgba(107,63,160,0.4)" : "none",
              }}
            >
              <SendIcon/>
            </button>
          </div>
          <p style={{
            textAlign: "center", fontSize: 11,
            color: "rgba(155,111,212,0.4)", marginTop: 10,
          }}>
            Enter to send  Shift+Enter for new line  Click clip icon for leaf diagnosis
          </p>
        </div>
      </div>
    </>
  );
}
