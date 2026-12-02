import React, { createContext, useContext, useState, useRef, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';

const SurveillanceContext = createContext(null);

export const useSurveillance = () => {
  const context = useContext(SurveillanceContext);
  if (!context) {
    throw new Error('useSurveillance must be used within a SurveillanceProvider');
  }
  return context;
};

export const SurveillanceProvider = ({ children }) => {
  // We keep video and canvas in memory. Don't attach to DOM directly here, React gets weird about stream lifecycles.
  const videoRef = useRef(document.createElement('video'));
  const canvasRef = useRef(document.createElement('canvas'));
  const streamRef = useRef(null);
  
  const wsRef = useRef(null);
  const audioCtxRef = useRef(null);
  const sirenIntervalRef = useRef(null);
  const isWaitingForResponse = useRef(false);

  const [isStreaming, setIsStreaming] = useState(false);
  const [activeCameraId, setActiveCameraId] = useState(null); // null means local webcam
  const [systemStats, setSystemStats] = useState({ fps: 0, latency: 0 });
  const [faces, setFaces] = useState([]);
  const [threats, setThreats] = useState([]);
  const [streamError, setStreamError] = useState(null);
  const [lowLightMode, setLowLightMode] = useState(false);
  const [inferenceMode, setInferenceMode] = useState('adaptive_hybrid');
  const [activeZone, setActiveZone] = useState('Main Lobby');
  const [wsStatus, setWsStatus] = useState('disconnected');

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      if (videoRef.current.srcObject) {
        const tracks = videoRef.current.srcObject.getTracks();
        tracks.forEach(track => track.stop());
        videoRef.current.srcObject = null;
      }
      videoRef.current.removeAttribute('src');
    }
    setIsStreaming(false);
    stopSiren();
    setFaces([]);
    setThreats([]);
    setSystemStats({ fps: 0, latency: 0 });
    
    isWaitingForResponse.current = false; 
  }, []);

  const startCamera = useCallback(async () => {
    try {
      stopCamera();
      
      setTimeout(async () => {
        try {
          if (!activeCameraId) {
            // Local webcam
            const stream = await navigator.mediaDevices.getUserMedia({
              video: { facingMode: "user" }
            });
            streamRef.current = stream;
            
            if (videoRef.current) {
              videoRef.current.src = "";
              videoRef.current.srcObject = stream;
              videoRef.current.setAttribute('autoplay', '');
              videoRef.current.setAttribute('muted', '');
              videoRef.current.setAttribute('playsinline', '');
              videoRef.current.autoplay = true;
              videoRef.current.playsInline = true;
              videoRef.current.muted = true;
              
              setTimeout(() => {
                videoRef.current.play().catch(e => {
                  console.error("Mobile play() blocked:", e);
                  document.body.addEventListener('touchstart', () => {
                    videoRef.current.play().catch(console.error);
                  }, { once: true });
                });
              }, 50);
            }
          }
          
          setStreamError(null);
          setIsStreaming(true);
          toast.success("Surveillance Feed Started");
        } catch (err) {
          console.error("Camera access denied or error:", err);
          setStreamError("Failed to access camera. Please check permissions.");
          setIsStreaming(false);
          toast.error("Camera access denied");
        }
      }, 100);
    } catch (err) {
      console.error("Initialization error:", err);
      setStreamError("Failed to initialize camera.");
      setIsStreaming(false);
    }
  }, [stopCamera, activeCameraId]);

  const playSiren = useCallback(() => {
    if (!audioCtxRef.current) {
      audioCtxRef.current = new (window.AudioContext || window.webkitAudioContext)();
    }
    
    let isHigh = true;
    sirenIntervalRef.current = setInterval(() => {
      if (!audioCtxRef.current) return;
      const osc = audioCtxRef.current.createOscillator();
      const gainNode = audioCtxRef.current.createGain();
      
      osc.type = 'square';
      osc.frequency.setValueAtTime(isHigh ? 800 : 400, audioCtxRef.current.currentTime);
      gainNode.gain.setValueAtTime(0.1, audioCtxRef.current.currentTime);
      gainNode.gain.exponentialRampToValueAtTime(0.01, audioCtxRef.current.currentTime + 0.4);
      
      osc.connect(gainNode);
      gainNode.connect(audioCtxRef.current.destination);
      osc.start();
      osc.stop(audioCtxRef.current.currentTime + 0.4);
      
      isHigh = !isHigh;
    }, 500);
  }, []);

  const stopSiren = useCallback(() => {
    if (sirenIntervalRef.current) {
      clearInterval(sirenIntervalRef.current);
      sirenIntervalRef.current = null;
    }
  }, []);

  const connectWebSocket = useCallback(() => {
    const token = localStorage.getItem('token');
    if (!token) {
      setWsStatus('disconnected');
      return;
    }

    let wsUrl;
    let urlBase = import.meta.env.VITE_API_URL ? new URL(import.meta.env.VITE_API_URL) : window.location;
    const protocol = urlBase.protocol === 'https:' ? 'wss:' : 'ws:';
    wsUrl = `${protocol}//${urlBase.host}/ws/surveillance?token=${token}`;
    
    if (activeCameraId) {
      wsUrl += `&camera_id=${activeCameraId}`;
    }
    
    const ws = new WebSocket(wsUrl);
    
    ws.onopen = () => setWsStatus('connected');
    
    ws.onmessage = (event) => {
      isWaitingForResponse.current = false;
      const data = JSON.parse(event.data);
      if (data.error) {
        console.error("WS Error:", data.error);
        return;
      }
      
      setFaces(data.results || []);
      setThreats(data.threats || []);
      
      let shouldPlaySiren = false;
      if (data.results) {
        for (const res of data.results) {
          if (['orange', 'red', 'critical'].includes(res.threat_level) && res.threat_persistence >= 3) {
            shouldPlaySiren = true;
            break;
          }
        }
      }
      
      if (shouldPlaySiren && !sirenIntervalRef.current) {
        playSiren();
      } else if (!shouldPlaySiren && sirenIntervalRef.current) {
        stopSiren();
      }

      setSystemStats({
        fps: data.processing_time_ms > 0 ? (1000 / data.processing_time_ms).toFixed(1) : 0,
        latency: data.processing_time_ms
      });
    };
    
    ws.onclose = () => {
      setWsStatus(isStreaming ? 'reconnecting' : 'disconnected');
      if (isStreaming) {
        setTimeout(connectWebSocket, 2000);
      }
    };
    
    wsRef.current = ws;
  }, [isStreaming, playSiren, stopSiren, activeCameraId]);

  useEffect(() => {
    let animationFrameId;
    let lastFrameTime = 0;
    const TARGET_FPS = 12;
    const frameInterval = 1000 / TARGET_FPS;

    const processFrame = (timestamp) => {
      if (!isStreaming || !videoRef.current || !canvasRef.current || !wsRef.current) {
        animationFrameId = requestAnimationFrame(processFrame);
        return;
      }

      if (activeCameraId) {
        // We are relying on RTSP push from backend, do not send frames
        animationFrameId = requestAnimationFrame(processFrame);
        return;
      }

      if (timestamp - lastFrameTime < frameInterval) {
        animationFrameId = requestAnimationFrame(processFrame);
        return;
      }

      if (videoRef.current.videoWidth === 0) {
        animationFrameId = requestAnimationFrame(processFrame);
        return;
      }

      if (wsRef.current.readyState === WebSocket.OPEN && !isWaitingForResponse.current) {
        lastFrameTime = timestamp;
        const video = videoRef.current;
        const canvas = canvasRef.current;
        const ctx = canvas.getContext('2d', { willReadFrequently: true }); // Optimized canvas

        let drawWidth = video.videoWidth;
        let drawHeight = video.videoHeight;
        
        // Reduced MAX dimension from 640 to 480 to drastically speed up toDataURL
        const MAX = 480; 
        if (drawWidth > drawHeight && drawWidth > MAX) {
          drawHeight = Math.round(drawHeight * (MAX / drawWidth));
          drawWidth = MAX;
        } else if (drawHeight > drawWidth && drawHeight > MAX) {
          drawWidth = Math.round(drawWidth * (MAX / drawHeight));
          drawHeight = MAX;
        }

        if (canvas.width !== drawWidth || canvas.height !== drawHeight) {
          canvas.width = drawWidth;
          canvas.height = drawHeight;
        }

        ctx.drawImage(video, 0, 0, drawWidth, drawHeight);
        // Reduced quality from 0.5 to 0.4 for faster base64 encoding and network transport
        const base64Image = canvas.toDataURL('image/jpeg', 0.4); 
        
        isWaitingForResponse.current = true;
        wsRef.current.send(JSON.stringify({
          frame: base64Image,
          frame_id: Date.now(),
          enhance_low_light: lowLightMode,
          inference_mode: inferenceMode,
          zone_name: activeZone
        }));
      }
      
      animationFrameId = requestAnimationFrame(processFrame);
    };

    if (isStreaming) {
      connectWebSocket();
      processFrame();
    } else if (wsRef.current) {
      wsRef.current.close();
    }

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [isStreaming, connectWebSocket, activeCameraId, lowLightMode, inferenceMode, activeZone]);

  const toggleSurveillance = () => {
    if (isStreaming) {
      stopCamera();
    } else {
      startCamera();
    }
  };

  const value = {
    isStreaming,
    streamError,
    systemStats,
    faces,
    threats,
    videoRef,
    toggleSurveillance,
    startCamera,
    stopCamera,
    lowLightMode,
    setLowLightMode,
    activeCameraId,
    setActiveCameraId,
    inferenceMode,
    setInferenceMode,
    activeZone,
    setActiveZone,
    wsStatus
  };

  return (
    <SurveillanceContext.Provider value={value}>
      {children}
    </SurveillanceContext.Provider>
  );
};
