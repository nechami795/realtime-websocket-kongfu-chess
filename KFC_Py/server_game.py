"""
Game Logic for Server
לוגיקת משחק עבור השרת

Extends the existing Game class to work without graphics and keyboard input.
מרחיב את מחלקת Game הקיימת לעבודה ללא גרפיקה וקלט מקלדת.

Used by the server to validate moves and manage game state.
משמש את השרת לאימות מהלכים וניהול מצב משחק.

Architecture:
ארכיטקטורה:
- Inherits all game logic from Game.py / יורש את כל לוגיקת המשחק מ-Game.py
- Disables graphics for server use / משבית גרפיקה לשימוש שרת
- Adds server-specific validation and serialization / מוסיף אימות וסריאליזציה ספציפיים לשרת
- Maintains compatibility with original game mechanics / שומר תאימות עם מכניקת המשחק המקורית
"""

from typing import List, Dict, Tuple, Optional
import logging

from Game import Game
from Board import Board
from Piece import Piece
from Command import Command

logger = logging.getLogger(__name__)

class ServerGame(Game):
    """
    Server-side game logic without graphics or keyboard input.
    לוגיקת משחק צד שרת ללא גרפיקה או קלט מקלדת.
    
    Validates moves and maintains authoritative game state.
    מאמת מהלכים ומחזיק מצב משחק סמכותי.
    
    Inherits from: Game.py (full chess game logic)
    יורש מ: Game.py (לוגיקת משחק שחמט מלאה)
    
    Key differences from Game.py:
    הבדלים מרכזיים מ-Game.py:
    - Graphics disabled / גרפיקה מושבתת
    - No keyboard input handling / ללא טיפול בקלט מקלדת
    - Added move validation for server / הוספת אימות מהלכים לשרת
    - Added state serialization for WebSocket / הוספת סריאליזציה למצב ל-WebSocket
    """
    
    def __init__(self, pieces: List[Piece], board: Board, pieces_root=None, img_factory=None):
        """Initialize ServerGame
        אתחול ServerGame
        
        Args:
            pieces: List of game pieces from Game.py / רשימת כלי משחק מ-Game.py
            board: Game board from Game.py / לוח משחק מ-Game.py
            pieces_root: Path to pieces directory / נתיב לתיקיית כלים
            img_factory: Image factory (unused in server) / מפעל תמונות (לא בשימוש בשרת)
        """
        # Initialize parent class
        super().__init__(pieces, board, pieces_root, img_factory)
        
        # Override graphics-related attributes
        self.graphics_enabled = False
        
    def validate_move(self, piece_id: str, from_pos: Tuple[int, int], to_pos: Tuple[int, int]) -> bool:
        """
        Validate if a move is legal - use Game.py's existing logic
        אימות אם מהלך חוקי - שימוש בלוגיקה הקיימת של Game.py
        
        Args:
            piece_id (str): ID of piece to move / מזהה הכלי לתנועה
            from_pos (Tuple[int, int]): Starting position / עמדת התחלה
            to_pos (Tuple[int, int]): Target position / עמדת יעד
            
        Returns:
            bool: True if move is valid / True אם המהלך תקף
            
        Uses Game.py methods:
        משתמש בשיטות Game.py:
        - piece_by_id: Get piece by ID / קבלת כלי לפי מזהה
        - current_cell(): Get piece position / קבלת עמדת כלי
        - board dimensions for bounds checking / מימדי לוח לבדיקת גבולות
        - pos mapping for collision detection / מיפוי עמדות לזיהוי התנגשויות
        - _side_of(): Check piece colors / בדיקת צבעי כלים
        """
        try:
            # Get the piece using Game.py's piece_by_id
            piece = self.piece_by_id.get(piece_id)
            if not piece:
                logger.warning(f"Piece {piece_id} not found")
                return False
            
            # Check if piece is at the from_pos using Game.py's current_cell()
            current_pos = piece.current_cell()
            if current_pos != from_pos:
                logger.warning(f"Piece {piece_id} is at {current_pos}, not {from_pos}")
                return False
            
            # Check bounds using board dimensions from Game.py
            if not (0 <= to_pos[0] < self.board.H_cells and 0 <= to_pos[1] < self.board.W_cells):
                logger.warning(f"Invalid destination position: {to_pos}")
                return False
            
            # Check collision using Game.py's pos mapping and _side_of method
            target_pieces = self.pos.get(to_pos, [])
            for target_piece in target_pieces:
                if self._side_of(piece.id) == self._side_of(target_piece.id):
                    logger.warning(f"Cannot capture own piece at {to_pos}")
                    return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error validating move: {e}")
            return False
    
    def execute_move(self, piece_id: str, from_pos: Tuple[int, int], to_pos: Tuple[int, int]) -> bool:
        """
        Execute a validated move using the original game logic.
        ביצוע מהלך מאומת באמצעות לוגיקת המשחק המקורית.
        
        Args:
            piece_id (str): ID of piece to move / מזהה הכלי לתנועה
            from_pos (Tuple[int, int]): Starting position / עמדת התחלה
            to_pos (Tuple[int, int]): Target position / עמדת יעד
            
        Returns:
            bool: True if move was executed successfully / True אם המהלך בוצע בהצלחה
            
        Uses Game.py methods:
        משתמש בשיטות Game.py:
        - validate_move(): Ensure move is legal / ודא שהמהלך חוקי
        - Command: Create move command / יצירת פקודת מהלך
        - _process_input(): Execute move using original logic / ביצוע מהלך באמצעות לוגיקה מקורית
        - game_time_ms(): Get current game time / קבלת זמן משחק נוכחי
        
        This method delegates to Game.py's proven move execution system.
        השיטה מאצילה למערכת ביצוע המהלכים המוכחת של Game.py.
        """
        try:
            # Validate the move first
            if not self.validate_move(piece_id, from_pos, to_pos):
                return False
            
            # Create a command using the original game structure
            cmd = Command(
                timestamp=self.game_time_ms(),
                piece_id=piece_id,
                type="move",
                params=[from_pos, to_pos]
            )
            
            # Use the original game's _process_input method
            # This handles all the complex logic: movement, captures, animations, etc.
            self._process_input(cmd)
            
            logger.info(f"Move executed: {piece_id} from {from_pos} to {to_pos}")
            return True
            
        except Exception as e:
            logger.error(f"Error executing move: {e}")
            return False
    
    
    # DELETED FUNCTIONS - Using Game.py instead to avoid code duplication:
    # פונקציות שנמחקו - משתמשים ב-Game.py במקום כדי למנוע שכפול קוד:
    
    # DELETED: _is_valid_position() - use board bounds check directly
    # נמחק: _is_valid_position() - השתמש בבדיקת גבולות לוח ישירות
    
    # DELETED: _are_same_color() - use Game.py's _side_of() method instead
    # נמחק: _are_same_color() - השתמש בשיטת _side_of() של Game.py במקום
    
    # DELETED: _capture_piece() - Game.py's _resolve_collisions() handles this
    # נמחק: _capture_piece() - _resolve_collisions() של Game.py מטפל בזה
    
    # DELETED: _check_pawn_promotion() - Game.py's _check_post_collision_promotions() handles this
    # נמחק: _check_pawn_promotion() - _check_post_collision_promotions() של Game.py מטפל בזה
    
    # DELETED: _capture_game_state() - not needed, Game.py manages state
    # נמחק: _capture_game_state() - לא נדרש, Game.py מנהל מצב
    
    # DELETED: is_checkmate() - Game.py has _check_and_announce_win()
    # נמחק: is_checkmate() - ל-Game.py יש _check_and_announce_win()
    
    # DELETED: is_check() - Game.py has check detection
    # נמחק: is_check() - ל-Game.py יש זיהוי שח
    
    # DELETED: get_valid_moves() - not needed for basic functionality
    # נמחק: get_valid_moves() - לא נדרש לפונקציונליות בסיסית
    
    def get_game_state_dict(self) -> Dict:
        """Get current game state as a dictionary for serialization
        קבלת מצב משחק נוכחי כמילון לסריאליזציה
        
        Returns:
            Dict: Game state with piece positions and info / מצב משחק עם עמדות ומידע כלים
            
        Uses Game.py methods:
        משתמש בשיטות Game.py:
        - self.pieces: Access to all game pieces / גישה לכל כלי המשחק
        - current_cell(): Get piece positions / קבלת עמדות כלים
        
        Note: This method is unique to ServerGame for WebSocket communication.
        הערה: השיטה ייחודית ל-ServerGame לתקשורת WebSocket.
        It's not code duplication - it's server-specific serialization.
        זה לא שכפול קוד - זה סריאליזציה ספציפית לשרת.
        """
        pieces_data = []
        for piece in self.pieces:
            current_pos = piece.current_cell()
            
            pieces_data.append({
                "id": piece.id,
                "position": list(current_pos),  # Convert tuple to list for JSON
                "type": piece.id[0] if len(piece.id) > 0 else "unknown",
                "color": piece.id[1] if len(piece.id) > 1 else "unknown"
            })
        
        logger.debug(f"Sending game state with {len(pieces_data)} pieces")
        return {
            "pieces": pieces_data
        }
    
    # DELETED: is_checkmate() - Game.py has _check_and_announce_win()
    # DELETED: is_check() - Game.py has check detection
    # DELETED: get_valid_moves() - not needed for basic functionality
    
    # Override methods that require graphics
    # עקיפת שיטות שדורשות גרפיקה
    def _draw(self):
        """Disabled for server
        מושבת עבור שרת"""
        pass
    
    def _show(self):
        """Disabled for server
        מושבת עבור שרת"""
        pass
    
    def run(self):
        """Override run method - server doesn't run the main game loop
        עקיפת שיטת run - השרת לא מריץ את לולאת המשחק הראשית
        
        Note: Server uses execute_move() directly instead of running continuous loop
        הערה: השרת משתמש ב-execute_move() ישירות במקום הרצת לולאה רציפה
        """
        logger.warning("ServerGame.run() called - this should not happen on server")
