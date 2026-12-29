import argparse
import cv2
import logging
import signal
import sys
from core.ingestion import AsyncVideoCapture
from core.inference_pipeline import InferencePipeline

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("run")

def main():
    parser = argparse.ArgumentParser(description="Hostile Posture Detection System")
    parser.add_argument("--source", type=str, default="0", help="Camera index or video file path")
    parser.add_argument("--simulate-threat", action="store_true", help="Inject fake threats for testing")
    parser.add_argument("--view", action="store_true", help="Show debug window (default: headless)")
    args = parser.parse_args()

    logger.info("Starting system with source: %s", args.source)

    ingest = AsyncVideoCapture(source=args.source)
    pipeline = InferencePipeline(simulate_threat=args.simulate_threat)

    def signal_handler(sig, frame):
        logger.info("Shutdown requested...")
        ingest.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    ingest.start()
    logger.info("Pipeline started. Press Ctrl+C to stop.")

    try:
        while not ingest.stopped:
            frame = ingest.get_frame()
            if frame is None:
                continue

            processed_frame, events = pipeline.process_frame(frame)

            for event in events:
                logger.warning("THREAT DETECTED: Subject %d | %s | Confidence: %.2f",
                               event.get("subject_id", -1),
                               event.get("type", "Unknown"),
                               event.get("score", 0.0))

            if args.view:
                cv2.imshow("TAC-VIEW Live Feed (Debug)", processed_frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

            # In Phase 2, we just loop. API will handle the sleep/frame timing in Phase 3.
    finally:
        ingest.stop()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
