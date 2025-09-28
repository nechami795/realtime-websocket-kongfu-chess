"""
Fixed Chess Game Client with Graphics
לקוח משחק שחמט עם גרפיקה מלאה

This client connects to a chess server via WebSocket and displays the game using the original Game.py graphics.
הלקוח מתחבר לשרת שחמט דרך WebSocket ומציג את המשחק באמצעות הגרפיקה המקורית של Game.py.

Architecture Overview:
סקירת ארכיטקטורה:
┌─────────────────┐    WebSocket    ┌─────────────────┐
│   Client        │◄───────────────►│   Server        │
│  (fixed_client) │                 │   (server.py)   │
│                 │                 │                 │
│ • Game.py loop  │                 │ • ServerGame    │
│ • Graphics      │                 │ • Validation    │
│ • User Input    │                 │ • Authority     │
│ • Sound         │                 │                 │
└─────────────────┘                 └─────────────────┘

Code Reuse Strategy:
אסטרטגיית שימוש חוזר בקוד:
- Client: Uses Game.py directly for all game logic / הלקוח: משתמש ב-Game.py ישירות לכל לוגיקת המשחק
- Server: Uses ServerGame (extends Game.py) for validation / השרת: משתמש ב-ServerGame (מרחיב Game.py) לאימות
- No duplicate game mechanics / אין מכניקת משחק כפולה
- Shared utility functions / פונקציות עזר משותפות

Flow:
זרימה:
1. User makes move in client / משתמש מבצע מהלך בלקוח
2. Client sends move to server / לקוח שולח מהלך לשרת
3. Server validates using Game.py logic / שרת מאמת באמצעות לוגיקת Game.py
4. Server broadcasts result to all clients / שרת משדר תוצאה לכל הלקוחות
5. Clients update display / לקוחות מעדכנים תצוגה

Architecture:
- Client handles display and user input locally / הלקוח מטפל בתצוגה ובקלט המשתמש מקומית
- Server validates moves and maintains authoritative game state / השרת מאמת מהלכים ומחזיק את מצב המשחק הסמכותי
- All moves are sent to server for validation / כל המהלכים נשלחים לשרת לאימות
"""

import asyncio
import websockets
import json
import logging
import threading
import time
import queue
import time
import os
import cv2
from typing import Dict, List, Optional, Tuple

# Import existing game components
from GameFactory import create_game
from GraphicsFactory import ImgFactory
from events.event_manager import EventType, Event

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_pieces_path():
    """Get the path to pieces directory - no duplicate code!
    קבלת הנתיב לתיקיית הכלים - ללא קוד כפול!
    
    Returns:
        str: Path to pieces directory / נתיב לתיקיית הכלים
        
    Note: This function prevents code duplication between client and server
    הערה: הפונקציה מונעת שכפול קוד בין הלקוח והשרת
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(current_dir), "pieces")

class FixedChessClient:
    """Chess game client with WebSocket communication and full graphics
    לקוח משחק שחמט עם תקשורת WebSocket וגרפיקה מלאה
    
    This class creates a chess client that:
    המחלקה יוצרת לקוח שחמט ש:
    - Connects to a chess server via WebSocket / מתחבר לשרת שחמט דרך WebSocket
    - Displays the game using original Game.py graphics / מציג את המשחק באמצעות הגרפיקה המקורית של Game.py
    - Sends user moves to server for validation / שולח מהלכי משתמש לשרת לאימות
    - Receives and displays moves from other players / מקבל ומציג מהלכים משחקנים אחרים
    
    Attributes:
        server_url (str): WebSocket server URL / כתובת שרת WebSocket
        websocket: WebSocket connection / חיבור WebSocket
        player_id (str): Unique player identifier / מזהה שחקן ייחודי
        player_color (str): Player color ('white' or 'black') / צבע השחקן ('לבן' או 'שחור')
        game (Game): Original Game.py instance / מופע המשחק המקורי של Game.py
    """
    def __init__(self, server_url="ws://localhost:8765"):
        self.server_url = server_url
        self.websocket = None
        self.player_id = None
        self.player_color = None
        self.current_turn = "white"
        self.game_status = "waiting"
        
        # Game components
        self.game = None
        self.should_exit = False
        
        # Initialize the game display
        self.init_game()
        
    def init_game(self):
        """Initialize the game display using existing components
        אתחול תצוגת המשחק באמצעות רכיבים קיימים
        
        Uses: GameFactory.create_game() from Game.py
        משתמש ב: GameFactory.create_game() מ-Game.py
        
        This method:
        השיטה:
        - Creates a full Game instance with graphics / יוצרת מופע Game מלא עם גרפיקה
        - Subscribes to game events for server communication / נרשמת לאירועי משחק לתקשורת שרת
        - Sets up event handlers for piece moves / מגדירה מטפלי אירועים לתנועות כלים
        
        Raises:
            Exception: If game initialization fails / אם אתחול המשחק נכשל
        """
        try:
            # Use shared function - no duplicate code!
            pieces_path = get_pieces_path()
            
            logger.info(f"Initializing game with pieces path: {pieces_path}")
            
            # Create the full game with graphics - exactly like the original
            self.game = create_game(pieces_path, ImgFactory())
            
            # The game already has event_manager, move_tracker, score_tracker and sound_manager!
            # We just need to subscribe to the events for server communication
            self.game.event_manager.subscribe(EventType.PIECE_MOVED, self._on_piece_moved)
            self.game.event_manager.subscribe(EventType.PIECE_CAPTURED, self._on_piece_captured)
            
            # Override the should_exit flag to control our client
            self.game.should_exit = False
            
            # Don't start game here - wait for run() method
            logger.info("Game display components initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize game display: {e}")
            import traceback
            logger.error(traceback.format_exc())
            raise
    
    async def connect(self):
        """Connect to the chess server
        התחברות לשרת השחמט
        
        Returns:
            bool: True if connection successful / True אם ההתחברות הצליחה
            
        This method establishes WebSocket connection to the server.
        השיטה יוצרת חיבור WebSocket לשרת.
        """
        try:
            logger.info(f"Connecting to server at {self.server_url}")
            self.websocket = await websockets.connect(self.server_url)
            logger.info("Connected to server")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to server: {e}")
            return False
    
    async def disconnect(self):
        """Disconnect from the server"""
        if self.websocket:
            await self.websocket.close()
            logger.info("Disconnected from server")
    
    async def send_message(self, data):
        """Send a message to the server"""
        if self.websocket:
            try:
                await self.websocket.send(json.dumps(data))
                logger.debug(f"Sent to server: {data}")
            except Exception as e:
                logger.error(f"Failed to send message: {e}")
    
    async def listen_for_messages(self):
        """Listen for messages from the server"""
        try:
            async for message in self.websocket:
                data = json.loads(message)
                await self.handle_server_message(data)
        except websockets.exceptions.ConnectionClosed:
            logger.info("Connection to server lost")
        except Exception as e:
            logger.error(f"Error listening for messages: {e}")
    
    async def handle_server_message(self, data):
        """Handle messages received from the server"""
        message_type = data.get("type")
        logger.info(f"Received from server: {data}")
        
        if message_type == "welcome":
            self.player_id = data.get("player_id")
            self.player_color = data.get("color")
            logger.info(f"Assigned as {self.player_color} player")
            
        elif message_type == "game_started":
            logger.info("Game has started!")
            await self.request_game_state()
            
        elif message_type == "game_state":
            self.update_game_state(data.get("state", {}))
            
        elif message_type == "move_executed":
            # Don't animate - the game handles moves internally
            # Just track for display in tables
            self.track_move(data)
            
        elif message_type == "capture_executed":
            # Don't animate - the game handles captures internally
            # Just track for display
            logger.info(f"Capture executed: {data.get('piece_id')} captured {data.get('captured')}")
            self.track_move(data)
            self.track_capture(data)
            
        elif message_type == "error":
            logger.error(f"Server error: {data.get('message')}")
            
        elif message_type == "player_disconnected":
            logger.warning("Other player disconnected")
    
    def update_game_state(self, state):
        """Update local game state based on server data - minimal interference"""
        try:
            # Update basic game info
            self.current_turn = state.get("current_turn", "white")
            self.game_status = state.get("game_status", "waiting")
            
            # Don't force piece positions - let the game handle moves naturally
            logger.info(f"Game state updated. Current turn: {self.current_turn}")
            logger.info(f"Game status: {self.game_status}")
            
        except Exception as e:
            logger.error(f"Error updating game state: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    async def request_game_state(self):
        """Request current game state from server"""
        await self.send_message({"type": "get_state"})
    
    async def send_move(self, piece_id, from_pos, to_pos):
        """Send a move request to the server
        שליחת בקשת מהלך לשרת
        
        Args:
            piece_id (str): ID of piece to move / מזהה הכלי לתנועה
            from_pos (tuple): Starting position (row, col) / עמדת התחלה (שורה, עמודה)
            to_pos (tuple): Target position (row, col) / עמדת יעד (שורה, עמודה)
            
        Uses: Game.py's _side_of() method to detect captures
        משתמש ב: שיטת _side_of() של Game.py לזיהוי אכילות
        
        This method:
        השיטה:
        - Detects if move is a capture using Game.py logic / מזהה אם המהלך הוא אכילה באמצעות לוגיקת Game.py
        - Sends appropriate message type to server / שולחת סוג הודעה מתאים לשרת
        - Uses original game's position mapping / משתמשת במיפוי עמדות של המשחק המקורי
        """
        # Check if this is a capture move using Game.py's pos mapping
        target_pieces = self.game.pos.get(to_pos, [])
        target_piece = target_pieces[0] if target_pieces else None
        move_type = "move"
        
        if target_piece:
            # Use Game.py's _side_of() method - no duplicate code!
            piece_side = self.game._side_of(piece_id)
            target_side = self.game._side_of(target_piece.id)
            if piece_side != target_side:
                move_type = "capture"
                logger.info(f"Detected capture move: {piece_id} will capture {target_piece.id}")
        
        move_data = {
            "type": move_type,
            "piece_id": str(piece_id),
            "from": list(from_pos),
            "to": list(to_pos)
        }
        
        if move_type == "capture" and target_piece:
            move_data["captured_piece"] = target_piece.id
        
        await self.send_message(move_data)
        logger.info(f"Sent {move_type} to server: {piece_id} from {from_pos} to {to_pos}")
    
    # DELETED: setup_input_handling() - Game.py already does this
    # DELETED: input_handler() - Game.py already does this
    # DELETED: handle_move_command() - Game.py already does this
    # DELETED: move_cursor() - Game.py already does this
    # DELETED: handle_select() - Game.py already does this
    
    # DELETED: get_piece_at_position() - use self.game.pos directly
    # DELETED: can_control_piece() - create simple helper instead
    
    def draw_game(self):
        """Use Game.py functions only - no duplicate code"""
        pass
    
    # DELETED: _draw_move_tables() - Game.py already has this
    # DELETED: _draw_score_panel() - Game.py already has this
    
    def _draw_player_cursor_only(self):
        """Draw only the current player's cursor - לצייר רק את הסמן של השחקן הנוכחי
        
        This method replaces Game.py's dual cursor display with single player cursor.
        השיטה מחליפה את התצוגה הכפולה של הסמנים ב-Game.py בסמן של שחקן יחיד.
        
        Uses:
        משתמש ב:
        - player_color to determine which cursor to show / player_color כדי לקבוע איזה סמן להציג
        - Game.py's cursor drawing logic / לוגיקת ציור הסמן של Game.py
        - Only shows the relevant player's cursor / מציג רק את הסמן של השחקן הרלוונטי
        """
        if not self.game or not self.player_color:
            return
            
        # Determine which player this client represents
        player_num = 1 if self.player_color == "white" else 2
        
        # Get the appropriate keyboard input and cursor info
        if player_num == 1 and self.game.kp1:
            kp = self.game.kp1
            last_attr = 'last_cursor1'
        elif player_num == 2 and self.game.kp2:
            kp = self.game.kp2
            last_attr = 'last_cursor2'
        else:
            return  # No valid keyboard input for this player
            
        # Draw only this player's cursor using Game.py's logic
        r, c = kp.get_cursor()
        
        # Calculate cursor position (same as Game.py)
        y1 = r * self.game.board.cell_H_pix + self.game.board.board_offset_y
        x1 = c * self.game.board.cell_W_pix + self.game.board.board_offset_x
        y2 = y1 + self.game.board.cell_H_pix - 1
        x2 = x1 + self.game.board.cell_W_pix - 1
        
        # Simple color scheme - only black, white, blue (same as Game.py)
        black_color = (0, 0, 0)
        white_color = (255, 255, 255)
        blue_color = (255, 0, 0)  # Blue in BGR
        
        if player_num == 1:
            # Player 1: White cursor with blue border
            main_color = white_color
            border_color = blue_color
        else:
            # Player 2: Black cursor with blue border
            main_color = black_color
            border_color = blue_color
        
        # Draw cursor (same as Game.py logic)
        # Outer blue border
        cv2.rectangle(self.game.curr_board.img.img, 
                     (x1 - 2, y1 - 2), (x2 + 2, y2 + 2), 
                     border_color, 3)
        
        # Inner border
        cv2.rectangle(self.game.curr_board.img.img, 
                     (x1, y1), (x2, y2), 
                     main_color, 2)
        
        # Update last cursor position (same as Game.py)
        prev = getattr(self.game, last_attr)
        if prev != (r, c):
            logger.debug("Player %s cursor moved to (%s, %s)", player_num, r, c)
            setattr(self.game, last_attr, (r, c))
    
    async def run(self):
        """Main client loop - integrate Game.py's loop with async properly
        לולאת הלקוח הראשית - שילוב נכון של לולאת Game.py עם async
        
        Uses: Exact same game loop as Game.py's _run_game_loop()
        משתמש ב: אותה לולאת משחק בדיוק כמו _run_game_loop() של Game.py
        
        This method:
        השיטה:
        - Runs game loop in main thread (required for OpenCV) / מריצה לולאת משחק בthread הראשי (נדרש ל-OpenCV)
        - Maintains async compatibility for WebSocket / שומרת תאימות async ל-WebSocket
        - Uses identical logic to original Game.py / משתמשת בלוגיקה זהה למשחק המקורי Game.py
        - Handles user input, graphics, and game mechanics / מטפלת בקלט משתמש, גרפיקה ומכניקת משחק
        
        Architecture Note: 
        הערת ארכיטקטורה:
        This contains necessary code duplication because OpenCV must run in main thread,
        but we need async for WebSocket communication.
        זה מכיל שכפול קוד נדרש כי OpenCV חייב לרוץ בthread הראשי,
        אבל אנחנו צריכים async לתקשורת WebSocket.
        """
        if not await self.connect():
            return
            
        # Start listening for server messages
        listen_task = asyncio.create_task(self.listen_for_messages())
        
        # Show initial display immediately
        logger.info("Starting client display...")
        
        try:
            logger.info("Client started. Game window should be open with full functionality.")
            
            # Initialize the game EXACTLY like Game.py's run() method
            self.game.event_manager.publish(Event(
                EventType.GAME_STARTED,
                {'game_time_ms': self.game.game_time_ms()}
            ))
            
            # Disable Game.py's default cursor drawing - we'll draw our own
            self.game.show_cursors = False
            
            # Add welcome message
            self.game.add_temp_message("Welcome to Chess Kingdom! Let the battle begin!", 4000)
            
            # Start user input thread
            self.game.start_user_input_thread()
            
            # Reset pieces like Game.py does
            start_ms = self.game.START_NS
            for p in self.game.pieces:
                p.reset(start_ms)
            
            # Make sure all pieces are properly positioned
            self.game._update_cell2piece_map()
            
            # Draw initial state to open the window
            self.game._draw()
            
            # Draw only this player's cursor (not both players like Game.py does)
            self._draw_player_cursor_only()
            
            self.game._show()
            
            logger.info("Game window should now be visible!")
            
            # Give OpenCV time to create the window
            await asyncio.sleep(0.1)
            
            # Run the EXACT same game loop as Game.py's _run_game_loop
            # This MUST be in main thread for pygame to work properly!
            while not self.should_exit and not self.game.should_exit:
                now = self.game.game_time_ms()

                for p in self.game.pieces:
                    p.update(now)

                # Ensure promoted queens maintain their graphics after state updates
                self.game._ensure_promoted_queens_graphics()

                self.game._update_cell2piece_map()

                while not self.game.user_input_queue.empty():
                    cmd = self.game.user_input_queue.get()
                    self.game._process_input(cmd)

                self.game._draw()
                
                # Draw only this player's cursor (not both players like Game.py does)
                self._draw_player_cursor_only()
                
                self.game._show()

                # First resolve collisions (captures), then check for promotions
                self.game._resolve_collisions()
                
                # Check for pawn promotions AFTER collisions are resolved
                self.game._check_post_collision_promotions()
                
                # Check for win condition and display message but don't exit
                self.game._check_and_announce_win()

                # Let other async tasks run
                await asyncio.sleep(0.05)  # 20 FPS
                
        except KeyboardInterrupt:
            logger.info("Client interrupted by user")
        finally:
            listen_task.cancel()
            await self.disconnect()
    
    def track_move(self, move_data):
        """Track a move for display in the move tables
        מעקב אחר מהלך להצגה בטבלאות המהלכים
        
        Args:
            move_data (Dict): Move information from server / מידע מהלך מהשרת
            
        Uses Game.py components:
        משתמש ברכיבי Game.py:
        - EventManager: To publish PIECE_MOVED events / לפרסום אירועי PIECE_MOVED
        - MoveTracker: Subscribes to events and updates display / נרשם לאירועים ומעדכן תצוגה
        
        This method:
        השיטה:
        - Converts server move data to Game.py event format / ממירה נתוני מהלך שרת לפורמט אירוע Game.py
        - Publishes events that MoveTracker can process / מפרסמת אירועים ש-MoveTracker יכול לעבד
        - Maintains move history display / שומרת תצוגת היסטוריית מהלכים
        """
        try:
            if not self.game or not hasattr(self.game, 'event_manager'):
                return
                
            # Extract move information
            piece_id = move_data.get('piece_id', '')
            from_pos = move_data.get('from', [])
            to_pos = move_data.get('to', [])
            player = move_data.get('player', '')
            
            # Convert positions to tuples if they're lists
            if isinstance(from_pos, list) and len(from_pos) == 2:
                from_pos = tuple(from_pos)
            if isinstance(to_pos, list) and len(to_pos) == 2:
                to_pos = tuple(to_pos)
            
            # Create and publish a PIECE_MOVED event to trigger MoveTracker            
            event = Event(
                event_type=EventType.PIECE_MOVED,
                data={
                    'piece': piece_id,  # MoveTracker expects 'piece' not 'piece_id'
                    'from': from_pos,   # MoveTracker expects 'from' not 'from_position'
                    'to': to_pos,       # MoveTracker expects 'to' not 'to_position'
                    'player': player,
                    'game_time_ms': self.game.game_time_ms() if hasattr(self.game, 'game_time_ms') else 0
                }
            )
            
            # Publish the event so MoveTracker can catch it
            self.game.event_manager.publish(event)
            
            logger.info(f"Published move event: {piece_id} from {from_pos} to {to_pos} by {player}")
            
        except Exception as e:
            logger.error(f"Error tracking move: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def track_capture(self, capture_data):
        """Track capture moves for move history display"""
        try:
            piece_id = capture_data.get('piece_id', '')
            captured_piece = capture_data.get('captured', '')
            from_pos = capture_data.get('from', [])
            to_pos = capture_data.get('to', [])
            player = capture_data.get('player', '')
            
            # Convert positions to tuples if they're lists
            if isinstance(from_pos, list) and len(from_pos) == 2:
                from_pos = tuple(from_pos)
            if isinstance(to_pos, list) and len(to_pos) == 2:
                to_pos = tuple(to_pos)
            
            # Create and publish a PIECE_CAPTURED event to trigger MoveTracker
            capture_event = Event(
                event_type=EventType.PIECE_CAPTURED,
                data={
                    'piece_type': captured_piece,  # The piece that was captured
                    'captured_by': piece_id,       # The piece that did the capturing
                    'from_position': from_pos,     # Where the capturing piece moved from
                    'position': to_pos,            # Where the capture occurred
                    'player': player,
                    'game_time_ms': self.game.game_time_ms() if hasattr(self.game, 'game_time_ms') else 0
                }
            )
            
            # Publish the capture event so MoveTracker can catch it
            self.game.event_manager.publish(capture_event)
            
            logger.info(f"Published capture event: {piece_id} captured {captured_piece} at {to_pos}")
            
        except Exception as e:
            logger.error(f"Error tracking capture: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def _on_piece_moved(self, event):
        """Handle piece moved events from the game
        טיפול באירועי תנועת כלים מהמשחק
        
        Args:
            event: PIECE_MOVED event from Game.py's EventManager
            event: אירוע PIECE_MOVED ממנהל האירועים של Game.py
            
        Uses: Game.py's _side_of() method for color detection
        משתמש ב: שיטת _side_of() של Game.py לזיהוי צבע
        
        This method:
        השיטה:
        - Receives move events from original game logic / מקבלת אירועי תנועה מלוגיקת המשחק המקורית
        - Filters moves to send only our pieces to server / מסננת תנועות לשלוח רק את הכלים שלנו לשרת
        - Prevents infinite loops in client-server communication / מונעת לולאות אינסופיות בתקשורת לקוח-שרת
        """
        try:
            if event.event_type == EventType.PIECE_MOVED:
                data = event.data
                piece_id = data.get('piece', '')
                from_pos = data.get('from', ())
                to_pos = data.get('to', ())
                
                # Only send moves for our own pieces to prevent infinite loops
                if piece_id and self.game:
                    # Use Game.py's _side_of() method - no duplicate code!
                    piece_side = self.game._side_of(piece_id)
                    piece_color = 'white' if piece_side == 'W' else 'black'
                    if piece_color == self.player_color:
                        # This is our piece moving - send to server
                        asyncio.create_task(self.send_move(piece_id, from_pos, to_pos))
                        
        except Exception as e:
            logger.error(f"Error handling piece moved event: {e}")
    
    def _on_piece_captured(self, event):
        """Handle piece captured events from the game"""
        try:
            if event.event_type == EventType.PIECE_CAPTURED:
                # The game already handles capture logic correctly
                # We just need to track it for display
                logger.info(f"Piece captured: {event.data}")
                        
        except Exception as e:
            logger.error(f"Error handling piece captured event: {e}")

# Main client entry point
async def main():
    client = FixedChessClient()
    await client.run()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nGoodbye!")
