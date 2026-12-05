#include "game.h"

#include <algorithm>
#include <numeric>
#include <queue>
#include <stdexcept>

namespace {
constexpr int kDirectionCount = 8;
constexpr int kRows[kDirectionCount] = {-1, -1, -1, 0, 0, 1, 1, 1};
constexpr int kCols[kDirectionCount] = {-1, 0, 1, -1, 1, -1, 0, 1};
}

Game::Game(GameConfig config)
    : m_config(config),
      m_rng(std::random_device{}()) {
    reset();
}

void Game::setConfig(GameConfig config) {
    m_config = config;
    reset();
}

void Game::reset() {
    if (m_config.rows <= 0 || m_config.cols <= 0) {
        throw std::invalid_argument("Board dimensions must be positive.");
    }
    if (m_config.mines <= 0 || m_config.mines >= m_config.rows * m_config.cols) {
        throw std::invalid_argument("Mine count must leave at least one safe cell.");
    }
    if (m_config.scanCapacity < 0) {
        throw std::invalid_argument("Scan capacity cannot be negative.");
    }

    m_board.assign(m_config.rows, std::vector<Cell>(m_config.cols));
    m_status = GameStatus::Ready;
    m_flagsUsed = 0;
    m_revealedSafe = 0;
    m_scansRemaining = m_config.scanCapacity;
    m_manualRevealActions = 0;
    m_firstRevealHandled = false;
}

bool Game::inBounds(int row, int col) const {
    return row >= 0 && row < m_config.rows && col >= 0 && col < m_config.cols;
}

bool Game::cellAt(int row, int col) const {
    return inBounds(row, col) && m_board[row][col].mine;
}

const GameConfig& Game::config() const {
    return m_config;
}

const Cell& Game::cell(int row, int col) const {
    return m_board[row][col];
}

GameStatus Game::status() const {
    return m_status;
}

int Game::rows() const {
    return m_config.rows;
}

int Game::cols() const {
    return m_config.cols;
}

int Game::flagsUsed() const {
    return m_flagsUsed;
}

int Game::minesTotal() const {
    return m_config.mines;
}

int Game::safeCellsTotal() const {
    return m_config.rows * m_config.cols - m_config.mines;
}

int Game::revealedSafeCells() const {
    return m_revealedSafe;
}

int Game::scansRemaining() const {
    return m_scansRemaining;
}

int Game::manualRevealActions() const {
    return m_manualRevealActions;
}

void Game::beginIfReady() {
    if (m_status != GameStatus::Ready) {
        return;
    }
    m_status = GameStatus::Playing;
    m_startedAt = Clock::now();
}

void Game::generateMines(int safeRow, int safeCol) {
    std::vector<Position> candidates;
    candidates.reserve(m_config.rows * m_config.cols);

    // Keep the first clicked 3x3 area safe. If a tiny custom board cannot
    // support that guarantee, fall back to protecting only the clicked cell.
    auto collect = [&](bool protectNeighbourhood) {
        candidates.clear();
        for (int row = 0; row < m_config.rows; ++row) {
            for (int col = 0; col < m_config.cols; ++col) {
                const bool inProtectedArea =
                    protectNeighbourhood &&
                    std::abs(row - safeRow) <= 1 &&
                    std::abs(col - safeCol) <= 1;
                if (!inProtectedArea) {
                    candidates.push_back({row, col});
                }
            }
        }
    };

    collect(true);
    if (static_cast<int>(candidates.size()) < m_config.mines) {
        collect(false);
    }
    if (static_cast<int>(candidates.size()) < m_config.mines) {
        throw std::runtime_error("Not enough cells to place mines.");
    }

    std::shuffle(candidates.begin(), candidates.end(), m_rng);
    for (int index = 0; index < m_config.mines; ++index) {
        m_board[candidates[index].row][candidates[index].col].mine = true;
    }
    calculateAdjacentMines();
}

void Game::calculateAdjacentMines() {
    for (int row = 0; row < m_config.rows; ++row) {
        for (int col = 0; col < m_config.cols; ++col) {
            int count = 0;
            for (int direction = 0; direction < kDirectionCount; ++direction) {
                const int nextRow = row + kRows[direction];
                const int nextCol = col + kCols[direction];
                if (cellAt(nextRow, nextCol)) {
                    ++count;
                }
            }
            m_board[row][col].adjacent = count;
        }
    }
}

void Game::revealSafeRegion(const std::vector<Position>& seeds) {
    std::queue<Position> pending;
    for (const Position& seed : seeds) {
        pending.push(seed);
    }

    while (!pending.empty()) {
        const Position current = pending.front();
        pending.pop();

        if (!inBounds(current.row, current.col)) {
            continue;
        }

        Cell& currentCell = m_board[current.row][current.col];
        if (currentCell.mine || currentCell.revealed || currentCell.flagged) {
            continue;
        }

        currentCell.revealed = true;
        ++m_revealedSafe;

        // A zero cell has no adjacent mines, so the entire connected zero
        // region and its numbered border can be revealed in one search.
        if (currentCell.adjacent != 0) {
            continue;
        }

        for (int direction = 0; direction < kDirectionCount; ++direction) {
            pending.push({current.row + kRows[direction],
                          current.col + kCols[direction]});
        }
    }
}

RevealOutcome Game::reveal(int row, int col) {
    if (!inBounds(row, col) ||
        (m_status != GameStatus::Ready && m_status != GameStatus::Playing)) {
        return RevealOutcome::NoChange;
    }

    Cell& target = m_board[row][col];
    if (target.revealed || target.flagged) {
        return RevealOutcome::NoChange;
    }

    if (!m_firstRevealHandled) {
        generateMines(row, col);
        m_firstRevealHandled = true;
        beginIfReady();
    } else {
        beginIfReady();
    }

    if (target.mine) {
        target.revealed = true;
        m_status = GameStatus::Lost;
        m_finishedAt = Clock::now();
        revealAllMines();
        return RevealOutcome::MineHit;
    }

    revealSafeRegion({{row, col}});
    ++m_manualRevealActions;

    if (m_manualRevealActions % 10 == 0 &&
        m_scansRemaining < m_config.scanCapacity) {
        ++m_scansRemaining;
    }

    finishIfWon();
    return RevealOutcome::SafeOpened;
}

bool Game::toggleFlag(int row, int col) {
    if (!inBounds(row, col) || m_status != GameStatus::Playing) {
        return false;
    }

    Cell& target = m_board[row][col];
    if (target.revealed) {
        return false;
    }

    if (target.flagged) {
        target.flagged = false;
        --m_flagsUsed;
        return true;
    }

    // Limiting flags to the mine count prevents an endless flag counter and
    // makes the remaining-mine display stay useful.
    if (m_flagsUsed >= m_config.mines) {
        return false;
    }

    target.flagged = true;
    ++m_flagsUsed;
    return true;
}

bool Game::pulseScan(int centerRow, int centerCol) {
    if (m_status != GameStatus::Playing ||
        m_scansRemaining <= 0 ||
        !inBounds(centerRow, centerCol)) {
        return false;
    }

    std::vector<Position> safeSeeds;
    for (int row = centerRow - 1; row <= centerRow + 1; ++row) {
        for (int col = centerCol - 1; col <= centerCol + 1; ++col) {
            if (inBounds(row, col)) {
                const Cell& candidate = m_board[row][col];
                if (!candidate.mine && !candidate.revealed && !candidate.flagged) {
                    safeSeeds.push_back({row, col});
                }
            }
        }
    }

    --m_scansRemaining;
    revealSafeRegion(safeSeeds);
    finishIfWon();
    return true;
}

void Game::revealAllMines() {
    for (int row = 0; row < m_config.rows; ++row) {
        for (int col = 0; col < m_config.cols; ++col) {
            if (m_board[row][col].mine) {
                m_board[row][col].revealed = true;
            }
        }
    }
}

void Game::finishIfWon() {
    if (m_status != GameStatus::Playing ||
        m_revealedSafe != safeCellsTotal()) {
        return;
    }

    m_status = GameStatus::Won;
    m_finishedAt = Clock::now();
    for (int row = 0; row < m_config.rows; ++row) {
        for (int col = 0; col < m_config.cols; ++col) {
            if (m_board[row][col].mine) {
                m_board[row][col].flagged = true;
            }
        }
    }
    m_flagsUsed = m_config.mines;
}

long long Game::secondsSinceStart(const Clock::time_point& end) const {
    if (m_status == GameStatus::Ready) {
        return 0;
    }
    return std::chrono::duration_cast<std::chrono::seconds>(
               end - m_startedAt)
        .count();
}

long long Game::elapsedSeconds() const {
    if (m_status == GameStatus::Won || m_status == GameStatus::Lost) {
        return secondsSinceStart(m_finishedAt);
    }
    return secondsSinceStart(Clock::now());
}

int Game::score() const {
    if (m_status != GameStatus::Won) {
        return 0;
    }

    const int rawScore =
        2400 - static_cast<int>(elapsedSeconds()) * 4 +
        m_scansRemaining * 100 +
        m_config.mines * 10;
    return std::max(0, rawScore);
}

bool Game::loadMineMapForTesting(
    const std::vector<std::vector<int>>& mineMap) {
    if (static_cast<int>(mineMap.size()) != m_config.rows) {
        return false;
    }

    int mineCount = 0;
    for (int row = 0; row < m_config.rows; ++row) {
        if (static_cast<int>(mineMap[row].size()) != m_config.cols) {
            return false;
        }
        for (int col = 0; col < m_config.cols; ++col) {
            if (mineMap[row][col] != 0) {
                ++mineCount;
            }
        }
    }

    if (mineCount != m_config.mines) {
        return false;
    }

    reset();
    for (int row = 0; row < m_config.rows; ++row) {
        for (int col = 0; col < m_config.cols; ++col) {
            m_board[row][col].mine = mineMap[row][col] != 0;
        }
    }
    calculateAdjacentMines();
    m_firstRevealHandled = true;
    m_status = GameStatus::Playing;
    m_startedAt = Clock::now();
    return true;
}
