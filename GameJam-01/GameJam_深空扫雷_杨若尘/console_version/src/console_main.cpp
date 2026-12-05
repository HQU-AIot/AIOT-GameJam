#include "../src/game.h"

#include <iomanip>
#include <iostream>
#include <limits>
#include <string>

namespace {
constexpr GameConfig kEasyConfig{9, 9, 10, 2};
constexpr GameConfig kDeepConfig{16, 16, 40, 2};

std::string statusName(GameStatus status) {
    switch (status) {
    case GameStatus::Ready:
        return "Ready";
    case GameStatus::Playing:
        return "Playing";
    case GameStatus::Won:
        return "Won";
    case GameStatus::Lost:
        return "Lost";
    }
    return "Unknown";
}

char cellSymbol(const Cell& cell) {
    if (cell.flagged) {
        return 'F';
    }
    if (!cell.revealed) {
        return '#';
    }
    if (cell.mine) {
        return '*';
    }
    if (cell.adjacent == 0) {
        return '.';
    }
    return static_cast<char>('0' + cell.adjacent);
}

void printBoard(const Game& game) {
    std::cout << "\n";
    std::cout << "    ";
    for (int col = 0; col < game.cols(); ++col) {
        std::cout << std::setw(3) << col + 1;
    }
    std::cout << '\n';

    for (int row = 0; row < game.rows(); ++row) {
        std::cout << std::setw(3) << row + 1 << ' ';
        for (int col = 0; col < game.cols(); ++col) {
            std::cout << "  " << cellSymbol(game.cell(row, col));
        }
        std::cout << '\n';
    }
}

void printStatus(const Game& game, const std::string& message) {
    std::cout << "\nStatus: " << statusName(game.status())
              << " | Time: " << game.elapsedSeconds() << "s"
              << " | Mines left: " << game.minesTotal() - game.flagsUsed()
              << " | Scans: " << game.scansRemaining()
              << " | Safe: " << game.revealedSafeCells()
              << "/" << game.safeCellsTotal() << '\n';

    if (game.status() == GameStatus::Won) {
        std::cout << "Final score: " << game.score() << '\n';
    }

    if (!message.empty()) {
        std::cout << message << '\n';
    }
}

bool readPosition(const Game& game, int& row, int& col) {
    if (!(std::cin >> row >> col)) {
        if (std::cin.eof()) {
            return false;
        }
        std::cin.clear();
        std::cin.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
        std::cout << "Coordinates must be two integers.\n";
        row = -1;
        col = -1;
        return false;
    }

    --row;
    --col;
    if (row < 0 || row >= game.rows() ||
        col < 0 || col >= game.cols()) {
        std::cout << "Coordinate is outside the board.\n";
        return false;
    }
    return true;
}

void printHelp() {
    std::cout
        << "\nCommands:\n"
        << "  r <row> <col>  Reveal a tile\n"
        << "  f <row> <col>  Add or remove a flag\n"
        << "  s <row> <col>  Pulse-scan the surrounding 3x3 area\n"
        << "  n              Start a new game with the current difficulty\n"
        << "  1              Switch to Easy 9x9 / 10 mines\n"
        << "  2              Switch to Deep 16x16 / 40 mines\n"
        << "  h              Show this help\n"
        << "  q              Quit\n";
}
}

int main() {
    Game game(kEasyConfig);
    std::string message = "Enter h for command help.";

    std::cout << "DEEP SPACE MINESWEEPER - CONSOLE EDITION\n";
    std::cout << "Coordinates are 1-based. '#' hidden, 'F' flag, '*' mine.\n";

    while (true) {
        printBoard(game);
        printStatus(game, message);
        message.clear();

        std::cout << "\n> ";
        std::string command;
        if (!(std::cin >> command)) {
            break;
        }

        if (command == "q" || command == "Q") {
            break;
        }

        if (command == "h" || command == "H" || command == "?") {
            printHelp();
            message = "Command help displayed.";
            continue;
        }

        if (command == "n" || command == "N") {
            game.reset();
            message = "New grid online.";
            continue;
        }

        if (command == "1") {
            game.setConfig(kEasyConfig);
            message = "Easy mode: 9x9, 10 mines.";
            continue;
        }

        if (command == "2") {
            game.setConfig(kDeepConfig);
            message = "Deep mode: 16x16, 40 mines.";
            continue;
        }

        if (command != "r" && command != "R" &&
            command != "f" && command != "F" &&
            command != "s" && command != "S") {
            std::cout << "Unknown command. Enter h for help.\n";
            message = "No action taken.";
            continue;
        }

        int row = -1;
        int col = -1;
        if (!readPosition(game, row, col)) {
            if (std::cin.eof()) {
                break;
            }
            message = "Invalid coordinate command.";
            continue;
        }

        if (command == "r" || command == "R") {
            const int scansBefore = game.scansRemaining();
            const RevealOutcome outcome = game.reveal(row, col);
            if (outcome == RevealOutcome::MineHit) {
                message = "Mine hit. Enter n to restart.";
            } else if (outcome == RevealOutcome::NoChange) {
                message = game.status() == GameStatus::Playing
                              ? "That tile is already revealed or flagged."
                              : "The current game has ended. Enter n to restart.";
            } else if (game.status() == GameStatus::Won) {
                message = "All safe cells revealed. Sector secured.";
            } else if (game.scansRemaining() > scansBefore) {
                message = "Ten manual reveals completed: restored one scan.";
            } else {
                message = "Safe area opened.";
            }
            continue;
        }

        if (command == "f" || command == "F") {
            if (game.toggleFlag(row, col)) {
                message = game.cell(row, col).flagged
                              ? "Flag added."
                              : "Flag removed.";
            } else {
                message = "This tile cannot be flagged now.";
            }
            continue;
        }

        if (command == "s" || command == "S") {
            if (game.pulseScan(row, col)) {
                message = "Pulse complete. Only safe tiles were revealed.";
            } else if (game.status() == GameStatus::Ready) {
                message = "Reveal a safe tile before using the scanner.";
            } else if (game.scansRemaining() == 0) {
                message = "No scan charges available.";
            } else {
                message = "The scanner cannot be used now.";
            }
        }
    }

    std::cout << "Game closed.\n";
    return 0;
}
