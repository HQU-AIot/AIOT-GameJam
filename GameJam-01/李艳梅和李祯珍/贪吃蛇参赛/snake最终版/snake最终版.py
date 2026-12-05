import turtle
from turtle import *                                                           #引用turtle函数
from random import randrange
import winsound

#画正方形
def square(x,y,size,color_name):
    hideturtle()
    up()
    goto(x,y)
    down()
    color(color_name)
    begin_fill()

    forward(size)
    left(90)
    forward(size)
    left(90)
    forward(size)
    left(90)
    forward(size)
    left(90)

    end_fill()


# 设置初始变量

snake = [[0, 0], [20, 0], [40, 0], [60, 0], [80, 0], [100, 0]]  # 蛇的初始长度
apple_x = randrange(-10, 10) * 20  # 苹果随机生成
apple_y = randrange(-10, 10) * 20
snake_aim_x = 20  # 初始方向向右走，每次移动20个像素
snake_aim_y = 0
score_pen = turtle.Turtle()
score_pen.speed(0)
score_pen.hideturtle()
score_pen.penup()
score_pen.color("white")
global score
# 设置画布
turtle.setup(1200, 1000)
turtle.screensize(1000, 800)
turtle.title("贪吃蛇")
turtle.tracer(0)
tracer(0)  # 关闭自动刷新
aim_x=0
aim_y=0


hideturtle()
tracer(0)

#定义方向
def change(x, y):
    global snake_aim_x, snake_aim_y
    if snake_aim_x+x!=0 and snake_aim_y+y!=0: #防止蛇 反向掉头
      snake_aim_x = x
      snake_aim_y = y
#  开场封面
def start_screen():
    clear()
    bgcolor("#333333")
    penup()
    goto(0,80)
    color("lime")
    write("贪吃蛇游戏",align="center",font=("Arial",40,"bold"))
    goto(0,20)
    color("white")
    write("按【空格键】开始游戏",align="center",font=("Arial",20,"normal"))
    goto(0,-20)
    write("方向键 w s a d 控制移动", align="center", font=("Arial", 16, "normal"))
    goto(0,-70)
    write("不能撞墙",align="center",font=("Arial", 16, "normal"))

def gameLOOP():
        global score,snake
        global apple_x, apple_y
        clear()  # 清除蛇移动时留下的轨迹
        new_head = ([snake[-1][0] + snake_aim_x, snake[-1][1] + snake_aim_y])  # 增加新蛇头，从右往左数蛇头为第一个（正数为倒数第一个），表示为—1
        snake.append(new_head)
        if new_head[0] < -480 or new_head[0] > 480 or new_head[1] < -400 or new_head[1] > 390:  # 死亡条件判断：撞墙
            penup()
            goto(0, 0)
            pendown()
            color("red")
            write("Game over!", align="center", font=("Arial", 40, "normal"))
            penup()
            goto(0,-40)
            color("red")
            write("按空格键重新开始", align="center", font=("Arial", 20, "normal"))
            update()
            winsound.PlaySound('die.play.wav', winsound.SND_ASYNC)
            return

        if snake[-1][0] != apple_x or snake[-1][1] != apple_y:  # 只要xy坐标任意一个与苹果不一样，那么就删掉吃掉的苹果的长度，也就是删掉蛇尾
            snake.pop(0)  # 去掉蛇尾
        else:  # 一样就不删掉蛇尾，并随机生成一个苹果
            apple_x = randrange(-20, 20) * 20
            apple_y = randrange(-20, 20) * 20
            score += 1
            winsound.PlaySound('eat.play.wav', winsound.SND_ASYNC)
        for n in range(len(snake)):
            square(snake[n][0], snake[n][1], 20, "black")
        square(apple_x, apple_y, 20, "red")
        # ← 新增：绘制分数
        score_pen.clear()
        score_pen.goto(-480, 360)
        score_pen.color("blue")
        score_pen.write(f"分数: {score}", align="left", font=("Arial", 20, "bold"))

        ontimer(gameLOOP, 400)
        update()
# 游戏主函数（空格触发）
def game_start():
    global snake,snake_aim_x,snake_aim_y,score
    print("游戏开始！")
    clear()
    snake=[[0, 0], [20, 0], [40, 0], [60, 0], [80, 0], [100, 0]]
    snake_aim_x = 20
    snake_aim_y = 0
    score=0
    gameLOOP()
    # 绘制背景
    bg_pen = turtle.Turtle()
    bg_pen.speed(0)
    bg_pen.hideturtle()
    bg_pen.penup()

    cell_size = 20
    screen_width = 1000
    height = 800
    colors = ["#d7e8d4", "#86c079"]

    for gy in range(-height // 2, height // 2, cell_size):
        for gx in range(-screen_width // 2, screen_width // 2, cell_size):
            color_idx = ((gx // cell_size) + (gy // cell_size)) % 2
            bg_pen.goto(gx, gy)
            bg_pen.pendown()
            bg_pen.fillcolor(colors[color_idx])
            bg_pen.begin_fill()
            for _ in range(4):
                bg_pen.forward(cell_size)
                bg_pen.left(90)
            bg_pen.end_fill()
            bg_pen.penup()

    turtle.update()



    # 定义函数





    gameLOOP()





# 绑定按键
start_screen()
onkey(game_start, "space")
screen=turtle.Screen()
getscreen().getcanvas().focus_set()
screen.onkey(lambda: change(0, 20), "w")  # 用键盘操控
screen.onkey(lambda: change(-20, 0), "a")
screen.onkey(lambda: change(0, -20), "s")
screen.onkey(lambda: change(20, 0), "d")
screen .listen()
listen()
getscreen().onkey(game_start, "space")
done()


