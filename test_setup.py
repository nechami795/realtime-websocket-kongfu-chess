#!/usr/bin/env python3
"""
Quick test script to check if the basic components work
"""

import sys
import os

def test_imports():
    """Test if all required modules can be imported"""
    print("Testing imports...")
    
    try:
        # Test basic Python imports
        import asyncio
        import json
        import logging
        print("✓ Basic Python modules")
        
        # Test game imports
        sys.path.append(os.path.join(os.path.dirname(__file__), 'KFC_Py'))
        
        from Command import Command
        from Board import Board  
        from Piece import Piece
        print("✓ Game core modules")
        
        from server_game import ServerGame
        print("✓ ServerGame module")
        
        print("All imports successful!")
        return True
        
    except ImportError as e:
        print(f"✗ Import error: {e}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

def test_websockets():
    """Test if websockets can be imported"""
    try:
        import websockets
        print("✓ websockets library available")
        return True
    except ImportError:
        print("✗ websockets library not found")
        print("Run: pip install websockets")
        return False

def test_keyboard():
    """Test if keyboard library can be imported"""
    try:
        import keyboard
        print("✓ keyboard library available")
        return True
    except ImportError:
        print("✗ keyboard library not found")
        print("Run: pip install keyboard")
        return False

def main():
    print("Chess Game - Component Test")
    print("=" * 40)
    
    success = True
    
    success &= test_imports()
    success &= test_websockets() 
    success &= test_keyboard()
    
    print("=" * 40)
    if success:
        print("✓ All tests passed! Ready to run the game.")
        print("\nTo start:")
        print("1. python KFC_Py/run.py server")
        print("2. python KFC_Py/run.py client  (in another terminal)")
        print("3. python KFC_Py/run.py client  (in a third terminal)")
    else:
        print("✗ Some tests failed. Please install missing dependencies.")
        print("\nTo install dependencies:")
        print("pip install -r requirements.txt")

if __name__ == "__main__":
    main()
