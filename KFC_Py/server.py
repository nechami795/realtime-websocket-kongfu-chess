"""
Chess Game Server
שרת משחק שחמט

Handles WebSocket connections and manages game state between two clients.
מטפל בחיבורי WebSocket ומנהל מצב משחק בין שני לקוחות.

Architecture:
ארכיטקטורה:
- Server is the authoritative source for game state / השרת הוא המקור הסמכותי למצב המשחק
- Validates all moves using Game.py logic / מאמת כל המהלכים באמצעות לוגיקת Game.py  
- Broadcasts game state updates to all clients / משדר עדכוני מצב משחק לכל הלקוחות
- Supports real-time gameplay with no turn restrictions / תומך במשחק בזמן אמת ללא הגבלות תור
"""

import asyncio
import websockets
import json
import logging
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, asdict
from enum import Enum

# Import existing game components
from GameFactory import create_game
from GraphicsFactory import ImgFactory
from Game import Game
from server_game import ServerGame
from Command import Command

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_pieces_path():
    """Get the path to pieces directory - no duplicate code!
    קבלת הנתיב לתיקיית הכלים - ללא קוד כפול!
    
    Returns:
        str: Path to pieces directory / נתיב לתיקיית הכלים
        
    Note: Shared function used by both client and server
    הערה: פונקציה משותפת המשמשת גם לקוח וגם שרת
    """
    import os
    current_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(current_dir), "pieces")

class PlayerColor(Enum):
    WHITE = "white"
    BLACK = "black"

@dataclass
class GameState:
    """Represents the current state of the game that can be serialized to JSON"""
    pieces: List[Dict]  # List of piece data
    current_turn: str   # "white" or "black"
    game_status: str    # "waiting", "playing", "finished"
    winner: Optional[str] = None
    board_state: Optional[Dict] = None

@dataclass
class ClientConnection:
    websocket: websockets.WebSocketServerProtocol
    player_id: str
    color: PlayerColor

class ChessGameServer:
    """WebSocket chess game server managing multiple clients
    שרת משחק שחמט WebSocket המנהל מספר לקוחות
    
    This server:
    השרת:
    - Accepts WebSocket connections from chess clients / מקבל חיבורי WebSocket מלקוחות שחמט
    - Validates moves using ServerGame (extends Game.py) / מאמת מהלכים באמצעות ServerGame (מרחיב את Game.py)
    - Maintains authoritative game state / מחזיק מצב משחק סמכותי
    - Broadcasts updates to all connected clients / משדר עדכונים לכל הלקוחות המחוברים
    - Supports real-time gameplay without turn restrictions / תומך במשחק בזמן אמת ללא הגבלות תור
    
    Attributes:
        clients (Dict): Connected client information / מידע לקוחות מחוברים
        game (ServerGame): Authoritative game instance / מופע משחק סמכותי
        current_turn (PlayerColor): Current player turn / תור שחקן נוכחי
        game_status (str): Current game status / סטטוס משחק נוכחי
    """
    def __init__(self, host="0.0.0.0", port=8765):
        self.host = host
        self.port = port
        self.clients: Dict[str, ClientConnection] = {}
        self.game: Optional[Game] = None
        self.current_turn = PlayerColor.WHITE
        self.game_status = "waiting"  # "waiting", "playing", "finished"
        
    async def start_server(self):
        """Start the WebSocket server"""
        logger.info(f"Starting Chess Game Server on {self.host}:{self.port}")
        async with websockets.serve(self.handle_client, self.host, self.port):
            logger.info("Server is running. Waiting for clients...")
            await asyncio.Future()  # Run forever
    
    async def handle_client(self, websocket, path=None):
        """Handle new client connections"""
        client_id = f"player_{len(self.clients) + 1}"
        logger.info(f"New client connected: {client_id}")
        
        # Assign color based on connection order
        if len(self.clients) == 0:
            color = PlayerColor.WHITE
        elif len(self.clients) == 1:
            color = PlayerColor.BLACK
        else:
            # Too many clients
            await websocket.send(json.dumps({
                "type": "error",
                "message": "Game is full. Only 2 players allowed."
            }))
            await websocket.close()
            return
            
        # Store client connection
        self.clients[client_id] = ClientConnection(websocket, client_id, color)
        
        # Send welcome message
        await self.send_to_client(client_id, {
            "type": "welcome",
            "player_id": client_id,
            "color": color.value,
            "message": f"Welcome! You are playing as {color.value}"
        })
        
        # If we have 2 players, start the game
        if len(self.clients) == 2:
            await self.start_game()
            
        try:
            async for message in websocket:
                await self.handle_message(client_id, message)
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Client {client_id} disconnected")
        finally:
            # Clean up when client disconnects
            if client_id in self.clients:
                del self.clients[client_id]
                logger.info(f"Removed client {client_id}")
                
                # If game was in progress, notify remaining client
                if self.game_status == "playing" and len(self.clients) > 0:
                    await self.broadcast({
                        "type": "player_disconnected",
                        "message": "Other player disconnected. Game paused."
                    })
                    self.game_status = "waiting"
    
    async def handle_message(self, client_id: str, message: str):
        """Handle messages from clients"""
        try:
            data = json.loads(message)
            message_type = data.get("type")
            
            logger.info(f"Received from {client_id}: {data}")
            
            if message_type == "move":
                await self.handle_move(client_id, data)
            elif message_type == "capture":
                await self.handle_move(client_id, data)  # Handle captures same as moves
            elif message_type == "get_state":
                await self.send_game_state(client_id)
            else:
                logger.warning(f"Unknown message type: {message_type}")
                
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON from {client_id}: {message}")
            await self.send_to_client(client_id, {
                "type": "error",
                "message": "Invalid JSON format"
            })
        except Exception as e:
            logger.error(f"Error handling message from {client_id}: {e}")
            await self.send_to_client(client_id, {
                "type": "error", 
                "message": "Sercdver error processing message"
            })
    
    async def handle_move(self, client_id: str, data: Dict):
        """Handle move requests from clients - REAL TIME MODE
        טיפול בבקשות מהלך מלקוחות - מצב זמן אמת
        
        Args:
            client_id (str): ID of client making the move / מזהה הלקוח המבצע המהלך
            data (Dict): Move data from client / נתוני מהלך מהלקוח
            
        Uses: 
        משתמש ב:
        - ServerGame.validate_move() and execute_move() / ServerGame.validate_move() ו-execute_move()
        - Game.py's piece ownership logic via piece_belongs_to_player() / לוגיקת בעלות כלים של Game.py דרך piece_belongs_to_player()
        
        This method:
        השיטה:
        - Validates piece ownership / מאמתת בעלות כלי
        - Checks move legality using Game.py logic / בודקת חוקיות מהלך באמצעות לוגיקת Game.py
        - Executes valid moves and broadcasts results / מבצעת מהלכים תקפים ומשדרת תוצאות
        - Supports real-time gameplay (no turn restrictions) / תומכת במשחק זמן אמת (ללא הגבלות תור)
        """
        if self.game_status != "playing":
            await self.send_to_client(client_id, {
                "type": "error",
                "message": "Game is not in progress"
            })
            return
            
        # Get client info to check piece ownership
        client = self.clients[client_id]
        
        # Extract move data
        from_pos = tuple(data.get("from", []))
        to_pos = tuple(data.get("to", []))
        piece_id = data.get("piece_id")
        
        if not from_pos or not to_pos or not piece_id:
            await self.send_to_client(client_id, {
                "type": "error",
                "message": "Invalid move data. Need from, to, and piece_id"
            })
            return
            
        # Check if the piece belongs to the client
        if not self.piece_belongs_to_player(piece_id, client.color):
            await self.send_to_client(client_id, {
                "type": "error",
                "message": "You can only move your own pieces"
            })
            return
            
        # Validate and execute move
        try:
            # Check if there's a piece at destination (potential capture)
            target_piece = None
            if self.game and to_pos in self.game.pos:
                pieces_at_dest = self.game.pos.get(to_pos, [])
                for piece in pieces_at_dest:
                    if not self.piece_belongs_to_player(piece.id, client.color):
                        target_piece = piece
                        break
            
            success = await self.execute_move(piece_id, from_pos, to_pos)
            if success:
                # NO TURN SWITCHING - both players can move anytime!
                
                # Check if capture occurred by comparing pieces before and after
                captured_piece = None
                if target_piece and target_piece not in self.game.pieces:
                    captured_piece = target_piece.id
                
                # Broadcast move information for tracking
                move_info = {
                    "type": "move_executed",
                    "piece_id": piece_id,
                    "from": list(from_pos),
                    "to": list(to_pos),
                    "player": client.color.value
                }
                
                if captured_piece:
                    move_info["captured"] = captured_piece
                    move_info["type"] = "capture_executed"
                
                await self.broadcast(move_info)
                
                # Broadcast updated game state to all clients
                await self.broadcast_game_state()
                
                # Check for game end conditions
                await self.check_game_end()
            else:
                await self.send_to_client(client_id, {
                    "type": "error",
                    "message": "Invalid move"
                })
        except Exception as e:
            logger.error(f"Error executing move: {e}")
            await self.send_to_client(client_id, {
                "type": "error",
                "message": "Error executing move"
            })
    
    async def execute_move(self, piece_id: str, from_pos: tuple, to_pos: tuple) -> bool:
        """Execute a move in the game and return success status"""
        if not self.game:
            return False
            
        # Use ServerGame's validation and execution methods
        try:
            return self.game.execute_move(piece_id, from_pos, to_pos)
        except Exception as e:
            logger.error(f"Error in execute_move: {e}")
            return False
    
    def piece_belongs_to_player(self, piece_id: str, player_color: PlayerColor) -> bool:
        """Check if a piece belongs to the given player - uses Game.py's _side_of()
        בדיקה אם כלי שייך לשחקן נתון - משתמש ב-_side_of() של Game.py
        
        Args:
            piece_id (str): ID of the piece / מזהה הכלי
            player_color (PlayerColor): Player's color / צבע השחקן
            
        Returns:
            bool: True if piece belongs to player / True אם הכלי שייך לשחקן
            
        Uses: Game.py's _side_of() method to avoid code duplication
        משתמש ב: שיטת _side_of() של Game.py כדי למנוע שכפול קוד
        
        This method replaces manual color checking with Game.py's proven logic.
        השיטה מחליפה בדיקת צבע ידנית בלוגיקה המוכחת של Game.py.
        """
        if not self.game or not piece_id:
            return False
        
        piece_side = self.game._side_of(piece_id)
        if player_color == PlayerColor.WHITE:
            return piece_side == 'W'
        elif player_color == PlayerColor.BLACK:
            return piece_side == 'B'
        
        return False
    
    async def start_game(self):
        """Initialize and start a new game
        אתחול והתחלת משחק חדש
        
        Uses:
        משתמש ב:
        - GameFactory.create_game() for initial setup / GameFactory.create_game() לאתחול ראשוני
        - ServerGame class (extends Game.py) for server logic / מחלקת ServerGame (מרחיבה את Game.py) ללוגיקת שרת
        
        This method:
        השיטה:
        - Creates authoritative game instance / יוצרת מופע משחק סמכותי
        - Notifies all clients game has started / מודיעה לכל הלקוחות שהמשחק התחיל
        - Broadcasts initial game state / משדרת מצב משחק ראשוני
        - Sets up real-time gameplay mode / מגדירה מצב משחק זמן אמת
        """
        logger.info("Starting new game with 2 players")
        
        try:
            # Use shared function - no duplicate code!
            pieces_path = get_pieces_path()
            
            # Create game using existing factory, but convert to ServerGame
            original_game = create_game(pieces_path, ImgFactory())
            
            # Create ServerGame with same pieces and board
            self.game = ServerGame(
                pieces=original_game.pieces,
                board=original_game.board,
                pieces_root=original_game.pieces_root,
                img_factory=original_game.img_factory
            )
            
            self.game_status = "playing"
            self.current_turn = PlayerColor.WHITE
            
            # Notify all clients that game is starting
            await self.broadcast({
                "type": "game_started",
                "message": "Real-time chess game started! Both players can move anytime - no turns!"
            })
            
            # Send initial game state
            await self.broadcast_game_state()
            
        except Exception as e:
            logger.error(f"Error starting game: {e}")
            await self.broadcast({
                "type": "error",
                "message": "Failed to start game"
            })
    
    async def send_to_client(self, client_id: str, data: Dict):
        """Send data to a specific client"""
        if client_id in self.clients:
            try:
                await self.clients[client_id].websocket.send(json.dumps(data))
            except websockets.exceptions.ConnectionClosed:
                logger.warning(f"Failed to send to {client_id}: connection closed")
    
    async def broadcast(self, data: Dict):
        """Send data to all connected clients"""
        if self.clients:
            message = json.dumps(data)
            await asyncio.gather(
                *[client.websocket.send(message) for client in self.clients.values()],
                return_exceptions=True
            )
    
    async def send_game_state(self, client_id: str):
        """Send current game state to a specific client"""
        state = self.get_game_state()
        await self.send_to_client(client_id, {
            "type": "game_state",
            "state": asdict(state)
        })
    
    async def broadcast_game_state(self):
        """Broadcast current game state to all clients"""
        state = self.get_game_state()
        await self.broadcast({
            "type": "game_state",
            "state": asdict(state)
        })
    
    def get_game_state(self) -> GameState:
        """Get current game state as a serializable object"""
        pieces_data = []
        if self.game:
            # Use ServerGame's method to get state
            game_state_dict = self.game.get_game_state_dict()
            pieces_data = game_state_dict.get("pieces", [])
        
        return GameState(
            pieces=pieces_data,
            current_turn=self.current_turn.value,
            game_status=self.game_status,
            winner=None  # TODO: Implement win detection
        )
    
    async def check_game_end(self):
        """Check if the game has ended (checkmate, stalemate, etc.)"""
        # TODO: Implement game end detection using existing game logic
        pass

# Main server entry point
async def main():
    server = ChessGameServer()
    await server.start_server()

if __name__ == "__main__":
    asyncio.run(main())
