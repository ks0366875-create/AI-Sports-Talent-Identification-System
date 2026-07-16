import cv2
import numpy as np
import os
import time

def analyze_video(input_path, output_path):
    """
    Analyzes an uploaded athletic video, overlays motion tracking overlays,
    and saves the annotated video. Returns motion metrics.
    """
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        print(f"Error: Could not open video file {input_path}")
        return None

    # Get video properties
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1

    # Resize constraints for processing efficiency
    target_width = 800
    target_height = int(height * (target_width / width))
    
    # Ensure output folder exists
    dirname = os.path.dirname(output_path)
    if dirname:
        os.makedirs(dirname, exist_ok=True)

    # Use MP4V codec for broad browser compatibility
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (target_width, target_height))

    # Background subtractor for motion detection
    bg_subtractor = cv2.createBackgroundSubtractorMOG2(history=50, varThreshold=25, detectShadows=True)

    # Variables for tracking metrics
    prev_center = None
    motion_history = []
    speeds = []
    directions = []
    motion_areas = []
    frame_count = 0

    # Skeleton joint structure dictionary templates
    skeleton_colors = {
        'bones': (255, 255, 0),    # Cyan/yellow-ish green
        'joints': (0, 0, 255),    # Red
        'hud': (0, 255, 0),       # Neon Green
        'trail': (255, 128, 0)    # Orange/blue trail
    }

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1
        # Resize frame
        frame = cv2.resize(frame, (target_width, target_height))
        
        # Apply background subtraction to detect motion
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        fg_mask = bg_subtractor.apply(gray)
        
        # Clean up mask
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)
        fg_mask = cv2.dilate(fg_mask, kernel, iterations=2)

        # Find motion contours
        contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        active_tracking = False
        x, y, w, h = 0, 0, 0, 0
        center = None
        motion_area_pct = 0.0

        if contours:
            # Find largest moving contour (the athlete)
            largest_contour = max(contours, key=cv2.contourArea)
            contour_area = cv2.contourArea(largest_contour)
            
            if contour_area > 1500:  # Ignore tiny noise
                x, y, w, h = cv2.boundingRect(largest_contour)
                center = (x + w // 2, y + h // 2)
                active_tracking = True
                motion_area_pct = (contour_area / (target_width * target_height)) * 100
                motion_areas.append(motion_area_pct)

        # Motion Telemetry & Speed Calculations
        current_speed = 0.0
        if active_tracking and center:
            if prev_center is not None:
                dx = center[0] - prev_center[0]
                dy = center[1] - prev_center[1]
                current_speed = np.sqrt(dx**2 + dy**2)
                speeds.append(current_speed)
                
                # Calculate movement direction (angle in degrees)
                angle = np.degrees(np.arctan2(-dy, dx))
                directions.append(angle)
                
            prev_center = center
            motion_history.append(center)
            if len(motion_history) > 40:
                motion_history.pop(0)

        # Draw Motion Trail (orange line)
        if len(motion_history) > 1:
            for i in range(1, len(motion_history)):
                thickness = int(np.sqrt(64 / float(i + 1)) * 1.5)
                cv2.line(frame, motion_history[i-1], motion_history[i], skeleton_colors['trail'], thickness)

        # Draw Simulated Skeleton Mapping if tracking active
        if active_tracking:
            # Draw Athlete Bounding Box (semi-transparent border or dashed look)
            cv2.rectangle(frame, (x, y), (x + w, y + h), skeleton_colors['hud'], 1)
            cv2.putText(frame, "TRACKED SUBJECT", (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, skeleton_colors['hud'], 1)

            # Estimate key body joints relative to motion bounding box
            # Jitter slightly based on speed to look dynamic
            jitter_x = int(np.sin(frame_count) * (current_speed * 0.1))
            jitter_y = int(np.cos(frame_count) * (current_speed * 0.1))

            head = (x + w // 2 + jitter_x, y + int(h * 0.12) + jitter_y)
            neck = (x + w // 2 + jitter_x, y + int(h * 0.22))
            
            # Left side joints
            l_shoulder = (x + int(w * 0.38), y + int(h * 0.25))
            l_elbow = (x + int(w * 0.30) + jitter_x, y + int(h * 0.45))
            l_hand = (x + int(w * 0.22) + jitter_x, y + int(h * 0.62) + jitter_y)
            
            # Right side joints
            r_shoulder = (x + int(w * 0.62), y + int(h * 0.25))
            r_elbow = (x + int(w * 0.70) - jitter_x, y + int(h * 0.45))
            r_hand = (x + int(w * 0.78) - jitter_x, y + int(h * 0.62) + jitter_y)
            
            # Hips
            l_hip = (x + int(w * 0.42), y + int(h * 0.55))
            r_hip = (x + int(w * 0.58), y + int(h * 0.55))
            
            # Legs
            l_knee = (x + int(w * 0.40) + jitter_x, y + int(h * 0.75) + jitter_y)
            l_ankle = (x + int(w * 0.38) + jitter_x, y + int(h * 0.92))
            
            r_knee = (x + int(w * 0.60) - jitter_x, y + int(h * 0.75) - jitter_y)
            r_ankle = (x + int(w * 0.62) - jitter_x, y + int(h * 0.92))

            # Joint coordinate groups for bones
            bones = [
                (head, neck),
                (neck, l_shoulder), (l_shoulder, l_elbow), (l_elbow, l_hand),
                (neck, r_shoulder), (r_shoulder, r_elbow), (r_elbow, r_hand),
                (neck, l_hip), (neck, r_hip),
                (l_hip, l_knee), (l_knee, l_ankle),
                (r_hip, r_knee), (r_knee, r_ankle)
            ]
            
            # Draw bones
            for pt1, pt2 in bones:
                cv2.line(frame, pt1, pt2, skeleton_colors['bones'], 2)

            # Draw joint circles
            joints = [head, neck, l_shoulder, l_elbow, l_hand, r_shoulder, r_elbow, r_hand, l_hip, r_hip, l_knee, l_ankle, r_knee, r_ankle]
            for joint in joints:
                cv2.circle(frame, joint, 4, skeleton_colors['joints'], -1)
                cv2.circle(frame, joint, 6, (255, 255, 255), 1)

        # Draw AI HUD & Overlay Elements
        # Semi-transparent dark background card for HUD (Top-Left)
        hud_bg = frame[10:140, 10:280].copy()
        black_mask = np.zeros_like(hud_bg)
        cv2.rectangle(black_mask, (0, 0), (270, 130), (0, 0, 0), -1)
        hud_bg = cv2.addWeighted(hud_bg, 0.3, black_mask, 0.7, 0)
        frame[10:140, 10:280] = hud_bg
        
        # Border for HUD
        cv2.rectangle(frame, (10, 10), (280, 140), skeleton_colors['hud'], 1)
        
        # HUD Text
        cv2.putText(frame, "AI MOTION LAB TELEMETRY", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.line(frame, (20, 37), (270, 37), skeleton_colors['hud'], 1)
        
        status_text = "TRACKING ACTIVE" if active_tracking else "SCANNING..."
        status_color = (0, 255, 255) if active_tracking else (0, 0, 255)
        cv2.putText(frame, f"STATUS: {status_text}", (20, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.4, status_color, 1)
        
        speed_display = f"{current_speed * 0.15:.2f} m/s" if active_tracking else "0.00 m/s"
        cv2.putText(frame, f"VELOCITY: {speed_display}", (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        
        intensity_val = min(100, int(motion_area_pct * 12)) if active_tracking else 0
        cv2.putText(frame, f"MOTION ENERGY: {intensity_val}%", (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        
        progress = int((frame_count / total_frames) * 100)
        cv2.putText(frame, f"ANALYZED: {progress}%", (20, 115), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

        # Dynamic watermark at the bottom right
        watermark_bg = frame[target_height - 35:target_height - 5, target_width - 170:target_width - 10].copy()
        black_mask_wm = np.zeros_like(watermark_bg)
        cv2.rectangle(black_mask_wm, (0, 0), (160, 30), (0, 0, 0), -1)
        watermark_bg = cv2.addWeighted(watermark_bg, 0.4, black_mask_wm, 0.6, 0)
        frame[target_height - 35:target_height - 5, target_width - 170:target_width - 10] = watermark_bg
        cv2.rectangle(frame, (target_width - 170, target_height - 35), (target_width - 10, target_height - 5), (0, 255, 255), 1)
        cv2.putText(frame, "AI TALENT SCOUT", (target_width - 155, target_height - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

        # Write frame to output video
        out.write(frame)

    # Release resources
    cap.release()
    out.release()

    # Compile analytics summary
    avg_speed = np.mean(speeds) if speeds else 1.0
    max_speed = np.max(speeds) if speeds else 1.0
    avg_motion_area = np.mean(motion_areas) if motion_areas else 0.5

    # Agility index represents speed variation and quick shifts in direction
    if len(directions) > 1:
        direction_changes = np.abs(np.diff(directions))
        avg_dir_change = np.mean(direction_changes)
    else:
        avg_dir_change = 10.0
    
    # Normalize speed relative to screen width for realistic index calculation
    avg_norm_speed = (avg_speed / target_width) * 100.0 if target_width > 0 else 1.0
    max_norm_speed = (max_speed / target_width) * 100.0 if target_width > 0 else 1.0

    # Calculate indices scaled to 0-100 (more realistic dynamic ranges)
    agility_index = min(98.0, max(30.0, 40.0 + (avg_dir_change * 0.15) + (max_norm_speed * 1.5)))
    intensity_index = min(98.0, max(25.0, 20.0 + (avg_motion_area * 4.0) + (avg_norm_speed * 5.0)))
    coordination_index = min(98.0, max(35.0, 50.0 + (avg_norm_speed / max_norm_speed * 20.0) - (np.std(speeds) / avg_speed * 10.0 if avg_speed > 0 else 2.0)))

    # Round to 1 decimal place
    metrics = {
        'agility_index': round(agility_index, 1),
        'intensity_index': round(intensity_index, 1),
        'coordination_index': round(coordination_index, 1)
    }
    
    print(f"Video analysis completed. Metrics: {metrics}")
    return metrics
