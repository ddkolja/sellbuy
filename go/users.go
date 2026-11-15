package main

import (
	"context"
	"time"

	"github.com/jackc/pgx/v5"
)

// GetUser получает пользователя по user_id
func GetUser(ctx context.Context, userID int64) (*User, error) {
	var user User
	err := pool.QueryRow(ctx,
		"SELECT user_id, username, first_name, plan, started_at FROM users WHERE user_id=$1",
		userID,
	).Scan(&user.UserID, &user.Username, &user.FirstName, &user.Plan, &user.StartedAt)

	if err == pgx.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &user, nil
}

// SaveUser сохраняет пользователя (создаёт или обновляет)
func SaveUser(ctx context.Context, data *User) error {
	_, err := pool.Exec(ctx, `
		INSERT INTO users (user_id, username, first_name, started_at)
		VALUES ($1, $2, $3, $4)
		ON CONFLICT (user_id) DO UPDATE 
		SET username = EXCLUDED.username, 
		    first_name = EXCLUDED.first_name`,
		data.UserID, data.Username, data.FirstName, data.StartedAt,
	)
	return err
}

// GetUsersByPlan получает пользователей по плану
func GetUsersByPlan(ctx context.Context, plan string) ([]User, error) {
	rows, err := pool.Query(ctx,
		"SELECT user_id, username, first_name, plan, started_at FROM users WHERE plan=$1 ORDER BY started_at",
		plan,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var users []User
	for rows.Next() {
		var u User
		if err := rows.Scan(&u.UserID, &u.Username, &u.FirstName, &u.Plan, &u.StartedAt); err != nil {
			return nil, err
		}
		users = append(users, u)
	}
	return users, nil
}

// UpdateUserPlan обновляет план пользователя
func UpdateUserPlan(ctx context.Context, userID int64, plan string) error {
	_, err := pool.Exec(ctx,
		"UPDATE users SET plan=$1 WHERE user_id=$2",
		plan, userID,
	)
	return err
}

// DeleteUser удаляет пользователя
func DeleteUser(ctx context.Context, userID int64) error {
	_, err := pool.Exec(ctx, "DELETE FROM users WHERE user_id=$1", userID)
	return err
}

// GetUserCount возвращает количество пользователей
func GetUserCount(ctx context.Context) (int64, error) {
	var count int64
	err := pool.QueryRow(ctx, "SELECT COUNT(*) FROM users").Scan(&count)
	return count, err
}

// GetNewUsersSince возвращает новых пользователей с указанной даты
func GetNewUsersSince(ctx context.Context, since time.Time) ([]User, error) {
	rows, err := pool.Query(ctx,
		"SELECT user_id, username, first_name, plan, started_at FROM users WHERE started_at>=$1 ORDER BY started_at",
		since,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var users []User
	for rows.Next() {
		var u User
		if err := rows.Scan(&u.UserID, &u.Username, &u.FirstName, &u.Plan, &u.StartedAt); err != nil {
			return nil, err
		}
		users = append(users, u)
	}
	return users, nil
}
