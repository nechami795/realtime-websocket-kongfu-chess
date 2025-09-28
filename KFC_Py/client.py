"""
Chess Game Client
Connects to the chess server via WebSocket and provides a user interface.
"""

import asyncio
import websockets
import json
import logging
import threading
import queue
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# Import existing components we'll reuse
from Graphics import Graphics
from Board import Board
from Command import Command
from KeyboardInput import KeyboardProcessor
from GameFactory import create_game
from GraphicsFactory import ImgFactory
from Piece import Piece

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class GamePiece:
    """Simplified piece representation for client"""
    id: str
    position: Tuple[int, int]
    piece_type: str  # P, K, Q, R, B, N
    color: str       # W, B
    state: str

class ChessGameClient:
    def __init__(self, server_url="ws://localhost:8765"):
        self.server_url = server_url
        self.websocket: Optional[websockets.WebSocketServerProtocol] = None
        self.player_id: Optional[str] = None
        self.player_color: Optional[str] = None
        self.game_pieces: Dict[str, GamePiece] = {}
        self.board: Optional[Board] = None
        self.graphics: Optional[Graphics] = None
        self.current_turn: str = "white"
        self.game_status: str = "waiting"
        
        # Game components for full graphics
        self.pieces: List[Piece] = []
        self.piece_by_id: Dict[str, Piece] = {}
        self.pos: Dict[Tuple[int, int], List[Piece]] = {}
        self.img_factory = None
        
        # UI state
        self.selected_piece: Optional[str] = None
        self.selected_position: Optional[Tuple[int, int]] = None
        self.cursor_position: Tuple[int, int] = (0, 0)
        
        # Input handling
        self.input_queue = queue.Queue()
        self.should_exit = False
        
        # Keyboard processor for local input
        self.keyboard_processor: Optional[KeyboardProcessor] = None
        
        # Timing
        self.START_NS = time.monotonic_ns()
        
        # Initialize the game display using existing components
        self.init_display()
        
    def init_display(self):
        """Initialize the graphical display using existing game components"""
        try:
            # Calculate the correct path to pieces directory
            import os
            current_dir = os.path.dirname(os.path.abspath(__file__))
            pieces_path = os.path.join(os.path.dirname(current_dir), "pieces")
            
            # Create the full game to get all pieces
            full_game = create_game(pieces_path, ImgFactory())
            self.board = full_game.board
            self.img_factory = full_game.img_factory
            
            # Keep all pieces from the game
            self.pieces = full_game.pieces
            self.piece_by_id = full_game.piece_by_id
            self.pos = {}
            
            # Keep the trackers for displaying move tables and scores
            self.move_tracker = full_game.move_tracker
            self.score_tracker = full_game.score_tracker
            self.event_manager = full_game.event_manager
            
            logger.info("Display initialized successfully with all pieces and trackers")
            
        except Exception as e:
            logger.error(f"Failed to initialize display: {e}")
            # Fallback to console mode
            self.board = None
            self.graphics = None
    
    def game_time_ms(self) -> int:
        """Get current game time in milliseconds"""
        return (time.monotonic_ns() - self.START_NS) // 1_000_000
        
    async def connect(self):
        """Connect to the chess server"""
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
    
    async def send_message(self, data: Dict):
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
    
    async def handle_server_message(self, data: Dict):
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
            await self.update_game_state(data.get("state", {}))
            
        elif message_type == "move_executed":
            # Track the move in our move tracker
            self.track_move(data)
            
        elif message_type == "error":
            logger.error(f"Server error: {data.get('message')}")
            
        elif message_type == "player_disconnected":
            logger.warning("Other player disconnected")
    
    def track_move(self, move_data: Dict):
        """Track a move for display in the move tables"""
        try:
            if hasattr(self, 'move_tracker') and hasattr(self, 'event_manager'):
                from events import Event, EventType
                
                # Create a move event
                event = Event(
                    EventType.PIECE_MOVED,
                    {
                        'piece_id': move_data.get('piece_id'),
                        'from_position': move_data.get('from'),
                        'to_position': move_data.get('to'),
                        'game_time_ms': self.game_time_ms(),
                        'player': move_data.get('player', 'unknown')
                    }
                )
                
                # Publish the event to update the move tracker
                self.event_manager.publish(event)
                
        except Exception as e:
            logger.warning(f"Could not track move: {e}")
            
    async def update_game_state(self, state: Dict):
        """Update local game state based on server data"""
        try:
            # Update GamePiece tracking
            self.game_pieces.clear()
            
            # Update pieces from server data
            for piece_data in state.get("pieces", []):
                # Create GamePiece for internal tracking
                game_piece = GamePiece(
                    id=piece_data["id"],
                    position=tuple(piece_data["position"]),
                    piece_type=piece_data["type"],
                    color=piece_data["color"],
                    state=piece_data["state"]
                )
                self.game_pieces[game_piece.id] = game_piece
                
                # Update existing piece position if it exists
                if piece_data["id"] in self.piece_by_id:
                    piece = self.piece_by_id[piece_data["id"]]
                    new_position = tuple(piece_data["position"])
                    
                    # Update the piece's physics position directly
                    if hasattr(piece, 'state') and hasattr(piece.state, 'physics'):
                        piece.state.physics._start_cell = new_position
                        piece.state.physics._end_cell = new_position
                        if self.board:
                            piece.state.physics._curr_pos_m = self.board.cell_to_m(new_position)
            
            # Update position mapping
            self.update_position_map()
            
            # Update game info
            self.current_turn = state.get("current_turn", "white")
            self.game_status = state.get("game_status", "waiting")
            
            logger.info(f"Game state updated. Active pieces: {len(self.game_pieces)}")
            
            # Trigger UI update
            self.draw_game()
            
        except Exception as e:
            logger.error(f"Error updating game state: {e}")
            import traceback
            logger.error(traceback.format_exc())
    

    def update_position_map(self):
        """Update the position mapping for pieces"""
        self.pos.clear()
        for piece in self.pieces:
            try:
                pos = piece.current_cell()
                if pos not in self.pos:
                    self.pos[pos] = []
                self.pos[pos].append(piece)
            except Exception as e:
                logger.warning(f"Could not get position for piece {piece.id}: {e}")
    
    async def request_game_state(self):
        """Request current game state from server"""
        await self.send_message({"type": "get_state"})
    
    async def send_move(self, piece_id: str, from_pos: Tuple[int, int], to_pos: Tuple[int, int]):
        """Send a move request to the server - REAL TIME MODE"""
        # NO TURN CHECKING - players can move their pieces anytime!
        
        move_data = {
            "type": "move",
            "piece_id": piece_id,
            "from": list(from_pos),
            "to": list(to_pos)
        }
        
        await self.send_message(move_data)
        logger.info(f"Sent move: {piece_id} from {from_pos} to {to_pos}")
    
    def setup_input_handling(self):
        """Set up keyboard input handling"""
        # Create keymap based on player color or use default
        keymap = {
            "up": "up", "down": "down", "left": "left", "right": "right",
            "enter": "select", "space": "select", "esc": "exit"
        }
        
        # For player 2, add WASD controls as well
        if self.player_color == "black":
            keymap.update({
                "w": "up", "s": "down", "a": "left", "d": "right",
                "f": "select", "g": "jump"
            })
        
        self.keyboard_processor = KeyboardProcessor(8, 8, keymap)  # 8x8 chess board
        
        # Start input thread
        input_thread = threading.Thread(target=self.input_handler, daemon=True)
        input_thread.start()
    
    def input_handler(self):
        """Handle keyboard input in a separate thread"""
        try:
            import keyboard
            
            def on_key_event(event):
                if event.event_type == "down":
                    action = self.keyboard_processor.process_key(event)
                    if action:
                        self.input_queue.put(action)
            
            keyboard.hook(on_key_event)
            keyboard.wait()
            
        except ImportError:
            logger.error("keyboard library not installed. Run: pip install keyboard")
        except Exception as e:
            logger.error(f"Error in input handler: {e}")
    
    async def process_input(self):
        """Process queued input actions"""
        while not self.input_queue.empty():
            action = self.input_queue.get()
            
            if action == "exit":
                self.should_exit = True
                return
                
            elif action in ("up", "down", "left", "right"):
                self.move_cursor(action)
                
            elif action == "select":
                await self.handle_select()
                
            self.draw_game()  # Redraw after input
    
    def move_cursor(self, direction: str):
        """Move the cursor on the board"""
        row, col = self.cursor_position
        
        if direction == "up":
            row = max(0, row - 1)
        elif direction == "down":
            row = min(7, row + 1)
        elif direction == "left":
            col = max(0, col - 1)
        elif direction == "right":
            col = min(7, col + 1)
            
        self.cursor_position = (row, col)
    
    async def handle_select(self):
        """Handle piece selection and movement"""
        current_pos = self.cursor_position
        
        if self.selected_piece is None:
            # Select piece at cursor
            piece = self.get_piece_at_position(current_pos)
            if piece and piece.color == self.player_color[0].upper():  # Check if it's player's piece
                self.selected_piece = piece.id
                self.selected_position = current_pos
                logger.info(f"Selected piece {piece.id} at {current_pos}")
        else:
            # Move selected piece to cursor position
            if current_pos == self.selected_position:
                # Deselect if clicking same position
                self.selected_piece = None
                self.selected_position = None
                logger.info("Deselected piece")
            else:
                # Send move command
                await self.send_move(self.selected_piece, self.selected_position, current_pos)
                self.selected_piece = None
                self.selected_position = None
    
    def get_piece_at_position(self, position: Tuple[int, int]) -> Optional[GamePiece]:
        """Get piece at the specified position"""
        for piece in self.game_pieces.values():
            if piece.position == position:
                return piece
        return None
    
    def draw_game(self):
        """Draw the current game state"""
        try:
            if self.board and len(self.pieces) > 0:
                # Use the graphical display
                self.draw_graphical_game()
            else:
                # Fallback to console display
                self.draw_console_game()
        except Exception as e:
            logger.error(f"Error drawing game: {e}")
            # Fallback to console
            self.draw_console_game()
    
    def draw_graphical_game(self):
        """Draw the game using the full graphical interface"""
        try:
            # Clone the board for drawing
            self.curr_board = self.board.clone()
            
            # Draw all pieces on the board
            now_ms = self.game_time_ms()
            for piece in self.pieces:
                try:
                    piece.draw_on_board(self.curr_board, now_ms)
                except Exception as e:
                    logger.warning(f"Could not draw piece {piece.id}: {e}")
            
            # Draw move tables (like in the original game)
            if hasattr(self, 'move_tracker') and hasattr(self, 'score_tracker'):
                self._draw_move_tables()
                self._draw_score_panel()
            
            # Draw cursor (simplified)
            self.draw_cursor_on_board(self.curr_board)
            
            # Draw selection indicator
            self.draw_selection_on_board(self.curr_board)
            
            # Show the board
            self.curr_board.show()
            
        except Exception as e:
            logger.error(f"Error in graphical drawing: {e}")
    
    def _draw_move_tables(self):
        """Draw clean move tables with black, white and turquoise colors."""
        try:
            # Get recent moves for both colors
            white_moves, black_moves = self.move_tracker.get_all_moves_by_color(10)
            
            # Calculate table positions based on actual board position
            board_width = self.board.W_cells * self.board.cell_W_pix
            board_height = self.board.H_cells * self.board.cell_H_pix
            
            # Use the actual board position
            screen_width = self.curr_board.img.img.shape[1]
            board_left = self.board.board_offset_x
            
            # Simple table dimensions
            table_width = 300
            table_spacing = 30
            row_height = 30
            
            # Left table (White moves)
            left_table_x = board_left - table_width - table_spacing
            table_y_start = self.board.board_offset_y
            
            # Right table (Black moves)
            right_table_x = board_left + board_width + table_spacing
            
            # Colors
            black_color = (0, 0, 0)
            white_color = (255, 255, 255)
            blue_color = (255, 0, 0)  # Blue in BGR format
            
            def draw_simple_table(x, y, moves, title, is_white_table=True):
                import cv2
                table_height = board_height
                max_visible_moves = (table_height - 70) // row_height
                
                displayed_moves = moves[-max_visible_moves:] if len(moves) > max_visible_moves else moves
                
                # White background
                cv2.rectangle(self.curr_board.img.img, 
                             (x, y), 
                             (x + table_width, y + table_height),
                             white_color, -1)
                
                # Black border
                cv2.rectangle(self.curr_board.img.img, 
                             (x, y), 
                             (x + table_width, y + table_height),
                             black_color, 2)
                
                # Title in blue
                self.curr_board.img.put_text(title, x + 10, y + 20, 0.6, blue_color, 2)
                
                # Line under title
                cv2.line(self.curr_board.img.img, 
                         (x + 10, y + 35), 
                         (x + table_width - 10, y + 35), 
                         black_color, 1)
                
                # Column headers
                self.curr_board.img.put_text("Time", x + 10, y + 50, 0.5, black_color, 1)
                self.curr_board.img.put_text("Move", x + 100, y + 50, 0.5, black_color, 1)
                
                # Draw moves
                for i, (time_str, move_str) in enumerate(displayed_moves):
                    y_pos = y + 70 + (i * row_height)
                    
                    if y_pos + row_height > y + table_height - 10:
                        break
                    
                    # Alternating background
                    if i % 2 == 1:
                        cv2.rectangle(self.curr_board.img.img, 
                                     (x + 5, y_pos - 10), 
                                     (x + table_width - 5, y_pos + 15),
                                     (240, 240, 240), -1)
                    
                    # Time in blue
                    self.curr_board.img.put_text(time_str, x + 10, y_pos, 0.4, blue_color, 1)
                    
                    # Move in black
                    self.curr_board.img.put_text(move_str, x + 100, y_pos, 0.4, black_color, 1)
            
            # Draw both tables
            if left_table_x > 0:
                draw_simple_table(left_table_x, table_y_start, white_moves, "WHITE MOVES", True)
            
            if right_table_x + table_width < screen_width:
                draw_simple_table(right_table_x, table_y_start, black_moves, "BLACK MOVES", False)
                
        except Exception as e:
            logger.warning(f"Could not draw move tables: {e}")
    
    def _draw_score_panel(self):
        """Draw simple score text."""
        try:
            # Get score data
            white_score, black_score = self.score_tracker.get_scores()
            
            # Center the text at the top
            screen_width = self.curr_board.img.img.shape[1]
            text_x = screen_width // 2 - 100
            text_y = 30
            
            # Blue color for the score text
            blue_color = (255, 0, 0)  # Blue in BGR format
            
            # Score text
            score_text = f"WHITE: {white_score}  -  BLACK: {black_score}"
            self.curr_board.img.put_text(score_text, text_x, text_y, 0.7, blue_color, 2)
            
        except Exception as e:
            logger.warning(f"Could not draw score panel: {e}")
            
    def draw_cursor_on_board(self, board: Board):
        """Draw cursor indicator on the board"""
        try:
            # Simple cursor drawing - you can enhance this
            row, col = self.cursor_position
            x_px, y_px = board.m_to_pix(board.cell_to_m((row, col)))
            
            # Draw a simple rectangle for cursor (this is very basic)
            # You might want to create a proper cursor sprite
            import cv2
            import numpy as np
            
            # Get the board image as numpy array
            board_img = board.img.img  # Assuming img.img is the numpy array
            
            # Draw cursor rectangle
            cv2.rectangle(board_img, (x_px, y_px), (x_px + board.cell_W_pix, y_px + board.cell_H_pix), 
                         (0, 255, 0), 3)  # Green rectangle
                         
        except Exception as e:
            logger.debug(f"Could not draw cursor: {e}")
    
    def draw_selection_on_board(self, board: Board):
        """Draw selection indicator on the board"""
        try:
            if self.selected_position:
                row, col = self.selected_position
                x_px, y_px = board.m_to_pix(board.cell_to_m((row, col)))
                
                import cv2
                
                # Get the board image as numpy array
                board_img = board.img.img
                
                # Draw selection rectangle
                cv2.rectangle(board_img, (x_px, y_px), (x_px + board.cell_W_pix, y_px + board.cell_H_pix),
                             (255, 255, 0), 4)  # Yellow rectangle
                             
        except Exception as e:
            logger.debug(f"Could not draw selection: {e}")
    
    def draw_console_game(self):
        """Draw the game using console output (fallback)"""
        # Simple console-based display for now
        # TODO: Implement proper graphics display
        
        print("\n" + "="*50)
        print(f"Player: {self.player_color} | REAL-TIME MODE | Status: {self.game_status}")
        print(f"Cursor: {self.cursor_position}")
        if self.selected_piece:
            print(f"Selected: {self.selected_piece} at {self.selected_position}")
        print("BOTH PLAYERS CAN MOVE ANYTIME!")
        print("="*50)
        
        # Draw board
        board = [["." for _ in range(8)] for _ in range(8)]
        
        # Place pieces
        for piece in self.game_pieces.values():
            row, col = piece.position
            if 0 <= row < 8 and 0 <= col < 8:
                symbol = piece.piece_type + piece.color[0].lower()
                board[row][col] = symbol
        
        # Mark cursor
        cursor_row, cursor_col = self.cursor_position
        if board[cursor_row][cursor_col] == ".":
            board[cursor_row][cursor_col] = "[]"
        else:
            board[cursor_row][cursor_col] = f"[{board[cursor_row][cursor_col]}]"
        
        # Mark selected piece
        if self.selected_position:
            sel_row, sel_col = self.selected_position
            if (sel_row, sel_col) != self.cursor_position:
                current = board[sel_row][sel_col]
                if current.startswith("[") and current.endswith("]"):
                    board[sel_row][sel_col] = f"*{current[1:-1]}*"
                else:
                    board[sel_row][sel_col] = f"*{current}*"
        
        # Print board
        print("   a  b  c  d  e  f  g  h")
        for i, row in enumerate(board):
            print(f"{8-i}  " + "  ".join(f"{cell:>2}" for cell in row))
        print()
    
    async def run(self):
        """Main client loop"""
        if not await self.connect():
            return
            
        # Set up input handling
        self.setup_input_handling()
        
        # Start listening for server messages
        listen_task = asyncio.create_task(self.listen_for_messages())
        
        # Show initial display
        self.draw_game()
        
        # Main game loop
        try:
            while not self.should_exit:
                await self.process_input()
                await asyncio.sleep(0.05)  # 20 FPS refresh rate
                
        except KeyboardInterrupt:
            logger.info("Client interrupted by user")
        finally:
            listen_task.cancel()
            await self.disconnect()

# Main client entry point
async def main():
    client = ChessGameClient()
    await client.run()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nGoodbye!")
