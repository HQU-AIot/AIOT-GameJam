#pragma once

#include <chrono>
#include <random>
#include <utility>
#include <vector>

struct Cell {
    bool mine = false;
    bool revealed = false;
    bool flagged = false;
    int adjacent = 0;
};

struct GameConfig {
    int rows = 9;
    int cols = 9;
    int mines = 10;
    int scanCapacity = 2;
};

enum class GameStatus {
    Ready,
    Playing,
    Won,
    Lost
};

enum class RevealOutcome {
    NoChange,
    SafeOpened,
    MineHit
};

class Game {
public:
    explicit Game(GameConfig config = {});

    void setConfig(GameConfig config);
    void reset();

    RevealOutcome reveal(int row, int col);
    bool toggleFlag(int row, int col);
    bool pulseScan(int centerRow, int centerCol);

    const GameConfig& config() const;
    const Cell& cell(int row, int col) const;
    GameStatus status() const;
    int rows() const;
    int cols() const;
    int flagsUsed() const;
    int minesTotal() const;
    int safeCellsTotal() const;
    int revealedSafeCells() const;
    int scansRemaining() const;
    int manualRevealActions() const;
    long long elapsedSeconds() const;
    int score() const;

    // Used by deterministic unit tests. A value of 1 means mine.
    bool loadMineMapForTesting(const std::vector<std::vector<int>>& mineMap);

private:
    using Clock = std::chrono::steady_clock;
    struct Position {
        int row = 0;
        int col = 0;
    };

    bool inBounds(int row, int col) const;
    bool cellAt(int row, int col) const;
    void generateMines(int safeRow, int safeCol);
    void calculateAdjacentMines();
    void revealSafeRegion(const std::vector<Position>& seeds);
    void revealAllMines();
    void finishIfWon();
    void beginIfReady();
    long long secondsSinceStart(const Clock::time_point& end) const;

    GameConfig m_config;
    std::vector<std::vector<Cell>> m_board;
    std::mt19937 m_rng;
    GameStatus m_status = GameStatus::Ready;
    Clock::time_point m_startedAt{};
    Clock::time_point m_finishedAt{};
    int m_flagsUsed = 0;
    int m_revealedSafe = 0;
    int m_scansRemaining = 0;
    int m_manualRevealActions = 0;
    bool m_firstRevealHandled = false;
};
