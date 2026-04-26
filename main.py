import cv2
import numpy as np
import pyautogui
import time
import keyboard
import threading
import json
import os
from datetime import datetime
import math
import webbrowser
from flask import Flask, render_template, jsonify
import psutil

class MoltyRoyaleBot:
    def __init__(self):
        self.load_config()
        self.running = False
        self.stats = {
            'kills': 0, 'loots': 0, 'heals': 0, 'games': 0,
            'hp': 100, 'ep': 100, 'status': 'IDLE'
        }
        self.last_hp = 100
        self.last_ep = 100
        self.create_templates()
        self.start_dashboard()
        print("🤖 Molty Royale AI v3.0 - Dashboard Ready!")
    
    def load_config(self):
        default_config = {
            "heal_threshold": 70,      # Auto heal jika HP < 70%
            "ep_threshold": 60,        # Auto heal EP < 60%
            "sensitivity": 0.8,
            "dashboard_port": 5000
        }
        try:
            with open('config.json', 'r') as f:
                self.config = json.load(f)
        except:
            self.config = default_config
            with open('config.json', 'w') as f:
                json.dump(default_config, f, indent=2)
    
    def create_templates(self):
        os.makedirs('templates', exist_ok=True)
        self.templates = {
            'M416': 'templates/M416.png',
            'AKM': 'templates/AKM.png', 
            'AWM': 'templates/AWM.png',
            'MedKit': 'templates/MedKit.png',
            'FirstAid': 'templates/FirstAid.png',
            'EnergyDrink': 'templates/EnergyDrink.png',
            'hp_bar': 'templates/hp_bar.png',
            'ep_bar': 'templates/ep_bar.png'
        }
    
    def detect_hp_ep(self, screen):
        """Deteksi HP & EP real-time"""
        # ROI HP/EP bar (adjust sesuai game)
        hp_roi = screen[30:80, 100:400]
        ep_roi = screen[30:80, 450:750]
        
        # Template matching HP bar
        hp_template = cv2.imread(self.templates['hp_bar'], 0) if os.path.exists(self.templates['hp_bar']) else None
        if hp_template is not None:
            gray_roi = cv2.cvtColor(hp_roi, cv2.COLOR_BGR2GRAY)
            result = cv2.matchTemplate(gray_roi, hp_template, cv2.TM_CCOEFF_NORMED)
            hp_percent = np.mean(result) * 100
        else:
            # Fallback: color detection (hijau=full, merah=low)
            hp_hsv = cv2.cvtColor(hp_roi, cv2.COLOR_BGR2HSV)
            green_mask = cv2.inRange(hp_hsv, (40, 50, 50), (80, 255, 255))
            hp_percent = (cv2.countNonZero(green_mask) / green_mask.size) * 100
        
        # EP detection
        ep_hsv = cv2.cvtColor(ep_roi, cv2.COLOR_BGR2HSV)
        blue_mask = cv2.inRange(ep_hsv, (100, 100, 50), (130, 255, 255))
        ep_percent = (cv2.countNonZero(blue_mask) / blue_mask.size) * 100
        
        return max(0, min(100, hp_percent)), max(0, min(100, ep_percent))
    
    def auto_heal(self, screen, hp, ep):
        """Auto heal HP & EP"""
        heal_items = ['MedKit', 'FirstAid']
        ep_items = ['EnergyDrink']
        
        if hp < self.config['heal_threshold'] and hp < self.last_hp:
            print(f"❤️ AUTO HEAL HP: {hp:.1f}%")
            # Cari & gunakan MedKit/FirstAid
            for item in heal_items:
                if loot := self.detect_loot(screen, [item]):
                    self.move_to(loot[0], loot[1])
                    time.sleep(0.3)
                    pyautogui.press('f')
                    time.sleep(1)
                    pyautogui.press('f')  # Use item
                    self.stats['heals'] += 1
                    break
        
        if ep < self.config['ep_threshold'] and ep < self.last_ep:
            print(f"⚡ AUTO HEAL EP: {ep:.1f}%")
            if loot := self.detect_loot(screen, ['EnergyDrink']):
                self.move_to(loot[0], loot[1])
                time.sleep(0.3)
                pyautogui.press('f')
                time.sleep(1)
                pyautogui.press('f')
                self.stats['heals'] += 1
    
    def detect_loot(self, screen, item_filter=None):
        """Deteksi loot dengan filter"""
        gray = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
        best_loot = None
        max_score = 0
        
        for item_name, template_path in self.templates.items():
            if item_filter and item_name not in item_filter:
                continue
                
            if os.path.exists(template_path):
                template = cv2.imread(template_path, 0)
                result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
                loc = np.where(result >= 0.75)
                
                for pt in zip(*loc[::-1]):
                    score = result[pt[1], pt[0]]
                    if score > max_score:
                        max_score = score
                        best_loot = (pt[0] + template.shape[1]//2, 
                                   pt[1] + template.shape[0]//2, item_name)
        
        return best_loot
    
    def detect_enemies(self, screen):
        """Enemy detection improved"""
        hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (0, 100, 100), (15, 255, 255))  # Red player outline
        mask |= cv2.inRange(hsv, (20, 100, 100), (35, 255, 255))  # Orange
        
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        enemies = []
        
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 1000 < area < 40000:
                x, y, w, h = cv2.boundingRect(cnt)
                if 0.3 < w/h < 1.5:  # Human shape
                    enemies.append((x + w//2, y + h//2, area))
        
        return sorted(enemies, key=lambda e: e[2], reverse=True)[:3]
    
    def move_to(self, x, y):
        """Smooth human-like movement"""
        screen_w, screen_h = pyautogui.size()
        center_x, center_y = screen_w//2, screen_h//2
        
        dx = (x - center_x) * self.config['sensitivity']
        dy = (y - center_y) * self.config['sensitivity']
        
        pyautogui.moveRel(int(dx*0.1), int(dy*0.1), duration=0.05)
    
    def game_loop(self):
        """Main AI loop"""
        while self.running:
            try:
                screen = pyautogui.screenshot()
                screen = cv2.cvtColor(np.array(screen), cv2.COLOR_RGB2BGR)
                
                # Update HP/EP
                hp, ep = self.detect_hp_ep(screen)
                self.stats['hp'] = hp
                self.stats['ep'] = ep
                self.last_hp, self.last_ep = hp, ep
                
                # AUTO HEAL
                self.auto_heal(screen, hp, ep)
                
                # LOOTING
                if loot := self.detect_loot(screen):
                    self.move_to(loot[0], loot[1])
                    time.sleep(0.2)
                    pyautogui.press('f')
                    self.stats['loots'] += 1
                    self.stats['status'] = f"LOOT: {loot[2]}"
                
                # ENEMY KILL
                enemies = self.detect_enemies(screen)
                for ex, ey, _ in enemies:
                    self.move_to(ex, ey)
                    distance = math.hypot(ex - pyautogui.position().x, ey - pyautogui.position().y)
                    if distance < 120:
                        pyautogui.click()
                        self.stats['kills'] += 1
                        self.stats['status'] = "KILLING!"
                
                self.stats['status'] = "PATROLLING" if not enemies else "ENGAGED"
                time.sleep(0.03)  # 33 FPS
                
            except Exception as e:
                print(f"Error: {e}")
                time.sleep(1)
    
    def start_dashboard(self):
        """Start Flask dashboard"""
        self.app = Flask(__name__)
        self.app.add_url_rule('/', 'index', self.dashboard_index)
        self.app.add_url_rule('/api/stats', 'stats', self.api_stats, methods=['GET'])
        
        def run_dashboard():
            self.app.run(port=self.config['dashboard_port'], debug=False, use_reloader=False)
        
        threading.Thread(target=run_dashboard, daemon=True).start()
        webbrowser.open(f'http://localhost:{self.config["dashboard_port"]}')
    
    def dashboard_index(self):
        return render_template_string(HTML_DASHBOARD)
    
    def api_stats(self):
        return jsonify(self.stats)
    
    def start(self):
        print("🎮 Bot Started! Dashboard: http://localhost:5000")
        print("Press 'q' to stop")
        self.running = True
        
        game_thread = threading.Thread(target=self.game_loop, daemon=True)
        game_thread.start()
        
        try:
            while self.running:
                if keyboard.is_pressed('q'):
                    break
                time.sleep(0.1)
        except:
            pass
        self.running = False

# HTML DASHBOARD
HTML_DASHBOARD = """
<!DOCTYPE html>
<html>
<head>
    <title>Molty Royale AI Dashboard</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', sans-serif; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .dashboard {
            max-width: 1200px; margin: 0 auto;
            display: grid; grid-template-columns: 1fr 1fr; gap: 30px;
        }
        .card {
            background: rgba(255,255,255,0.95); 
            border-radius: 20px; padding: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            backdrop-filter: blur(10px);
        }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; }
        .stat-item {
            text-align: center; padding: 20px;
            background: linear-gradient(45deg, #ff6b6b, #feca57);
            color: white; border-radius: 15px;
            font-size: 24px; font-weight: bold;
        }
        .hp-bar, .ep-bar {
            width: 100%; height: 30px; border-radius: 15px;
            background: #e0e0e0; overflow: hidden; margin: 10px 0;
        }
        .hp-fill { background: linear-gradient(90deg, #ff4757, #ff6b6b); height: 100%; transition: width 0.3s; }
        .ep-fill { background: linear-gradient(90deg, #3742fa, #2f3542); height: 100%; transition: width 0.3s; }
        .status { 
            font-size: 28px; font-weight: bold; 
            padding: 20px; border-radius: 15px; text-align: center;
            background: linear-gradient(45deg, #00b894, #00cec9);
            color: white; margin: 20px 0;
        }
        .controls { grid-column: span 2; text-align: center; }
        button { 
            padding: 15px 30px; font-size: 18px; 
            border: none; border-radius: 50px; 
            background: #ff6b6b; color: white; cursor: pointer;
            margin: 10px; transition: all 0.3s;
        }
        button:hover { transform: scale(1.05); box-shadow: 0 10px 20px rgba(0,0,0,0.2); }
        @media (max-width: 768px) { .dashboard { grid-template-columns: 1fr; } }
    </style>
</head>
<body>
    <div class="dashboard">
        <div class="card">
            <h1 style="text-align:center; color:#333; margin-bottom:30px;">🤖 AI STATUS</h1>
            <div class="stats-grid">
                <div class="stat-item">🎯 Kills: <span id="kills">0</span></div>
                <div class="stat-item">🛒 Loots: <span id="loots">0</span></div>
                <div class="stat-item">❤️ Heals: <span id="heals">0</span></div>
                <div class="stat-item">📊 Games: <span id="games">0</span></div>
            </div>
            
            <div style="margin-top:30px;">
                <div>HP: <span id="hp">100</span>%</div>
                <div class="hp-bar"><div class="hp-fill" id="hp-fill" style="width:100%"></div></div>
                
                <div>EP: <span id="ep">100</span>%</div>
                <div class="ep-bar"><div class="ep-fill" id="ep-fill" style="width:100%"></div></div>
            </div>
            
            <div class="status" id="status">PATROLLING...</div>
        </div>
        
        <div class="card">
            <h2 style="text-align:center; color:#333;">⚙️ CONTROLS</h2>
            <div class="controls">
                <button onclick="toggleBot()">⏸️ PAUSE/RESUME</button><br>
                <button onclick="emergencyStop()">🛑 EMERGENCY STOP</button>
            </div>
        </div>
    </div>

    <script>
        function updateStats() {
            fetch('/api/stats')
                .then(r => r.json())
                .then(data => {
                    document.getElementById('kills').textContent = data.kills;
                    document.getElementById('loots').textContent = data.loots;
                    document.getElementById('heals').textContent = data.heals;
                    document.getElementById('games').textContent = data.games;
                    document.getElementById('hp').textContent = data.hp;
                    document.getElementById('ep').textContent = data.ep;
                    document.getElementById('status').textContent = data.status;
                    
                    // Update bars
                    document.getElementById('hp-fill').style.width = data.hp + '%';
                    document.getElementById('ep-fill').style.width = data.ep + '%';
                });
        }
        
        setInterval(updateStats, 1000);
        updateStats();
        
        function toggleBot() { alert('Feature coming soon!'); }
        function emergencyStop() { alert('Bot stopped!'); }
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    bot = MoltyRoyaleBot()
    bot.start()
