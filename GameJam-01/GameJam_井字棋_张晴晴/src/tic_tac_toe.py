import tkinter as tk
from tkinter import messagebox
import random

root = tk.Tk()
root.title("AI 挑战赛 - 张晴晴的专属井字棋")
root.configure(bg="#1e1e2e")  # 科技风深色背景
root.geometry("400x550")
root.resizable(False, False)

board = [" " for _ in range(9)]
player_score = 0
ai_score = 0
is_player_turn = True  # 玩家先手

win_combos = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6)
]


def check_win():
    for combo in win_combos:
        if board[combo[0]] == board[combo[1]] == board[combo[2]] != " ":
            return board[combo[0]]
    if " " not in board:
        return "Tie"
    return None


def get_best_move():
    for combo in win_combos:
        if board[combo[0]] == board[combo[1]] == "O" and board[combo[2]] == " ":
            return combo[2]
        if board[combo[0]] == board[combo[2]] == "O" and board[combo[1]] == " ":
            return combo[1]
        if board[combo[1]] == board[combo[2]] == "O" and board[combo[0]] == " ":
            return combo[0]

    for combo in win_combos:
        if board[combo[0]] == board[combo[1]] == "X" and board[combo[2]] == " ":
            return combo[2]
        if board[combo[0]] == board[combo[2]] == "X" and board[combo[1]] == " ":
            return combo[1]
        if board[combo[1]] == board[combo[2]] == "X" and board[combo[0]] == " ":
            return combo[0]

    if board[4] == " ":
        return 4

    corners = [0, 2, 6, 8]
    empty_corners = [c for c in corners if board[c] == " "]
    if empty_corners:
        return random.choice(empty_corners)

    empty_cells = [i for i, v in enumerate(board) if v == " "]
    if empty_cells:
        return random.choice(empty_cells)
    return -1


def ai_move():
    global is_player_turn
    difficulty = difficulty_var.get()

    if difficulty == "简单" and random.random() < 0.7:
        empty_cells = [i for i, v in enumerate(board) if v == " "]
        if empty_cells:
            move = random.choice(empty_cells)
        else:
            return
    else:
        move = get_best_move()

    if move != -1:
        board[move] = "O"
        # 【修改点：O 变成了正红色】
        buttons[move].config(text="O", fg="red")

        winner = check_win()
        if winner == "O":
            global ai_score
            ai_score += 1
            update_score()
            messagebox.showinfo("游戏结束", "电脑赢了！再接再厉！")
            reset_game()
        elif winner == "Tie":
            messagebox.showinfo("游戏结束", "平局！势均力敌！")
            reset_game()
        else:
            is_player_turn = True
            status_label.config(text="轮到你落子 (X)", fg="#89b4fa")


def on_click(index):
    global is_player_turn, player_score
    if not is_player_turn:
        return

    if board[index] == " ":
        board[index] = "X"
        # 【修改点：X 变成了正蓝色】
        buttons[index].config(text="X", fg="blue")

        winner = check_win()
        if winner == "X":
            player_score += 1
            update_score()
            messagebox.showinfo("游戏结束", "太棒了！你战胜了电脑！")
            reset_game()
        elif winner == "Tie":
            messagebox.showinfo("游戏结束", "平局！")
            reset_game()
        else:
            is_player_turn = False
            status_label.config(text="电脑正在思考...", fg="#a6e3a1")
            root.after(500, ai_move)


def update_score():
    score_label.config(text=f"你: {player_score}   |   电脑: {ai_score}")


def reset_game():
    global board, is_player_turn
    board = [" " for _ in range(9)]
    is_player_turn = True
    status_label.config(text="轮到你落子 (X)", fg="#89b4fa")
    for btn in buttons:
        btn.config(text=" ", state="normal")


# --- UI 布局 ---
status_label = tk.Label(root, text="轮到你落子 (X)", font=('Microsoft YaHei', 16, 'bold'), bg="#1e1e2e", fg="#89b4fa")
status_label.pack(pady=10)

score_label = tk.Label(root, text="你: 0   |   电脑: 0", font=('Microsoft YaHei', 14), bg="#1e1e2e", fg="#cdd6f4")
score_label.pack(pady=5)

difficulty_var = tk.StringVar(root)
difficulty_var.set("困难")
difficulty_menu = tk.OptionMenu(root, difficulty_var, "简单", "困难")
difficulty_menu.config(bg="#313244", fg="white", font=('Microsoft YaHei', 12))
difficulty_menu.pack(pady=5)

board_frame = tk.Frame(root, bg="#1e1e2e")
board_frame.pack(pady=10)

buttons = []
for i in range(9):
    btn = tk.Button(board_frame, text=" ", font=('Microsoft YaHei', 30, 'bold'), width=3, height=1,
                    bg="#313244", activebackground="#45475a", relief="flat", cursor="hand2",
                    command=lambda i=i: on_click(i))
    row = i // 3
    col = i % 3
    btn.grid(row=row, column=col, padx=4, pady=4)
    buttons.append(btn)

reset_btn = tk.Button(root, text="重新开始", font=('Microsoft YaHei', 14, 'bold'),
                      bg="#a6e3a1", fg="#1e1e2e", relief="flat", cursor="hand2",
                      command=reset_game)
reset_btn.pack(pady=15)

root.mainloop()