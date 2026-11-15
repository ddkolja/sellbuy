package main

import (
	"time"
)

// Окно работы с покупателями: 10:30–19:30 по Москве (business_hours.py старого бота).
var (
	moscow    = time.FixedZone("MSK", 3*60*60) // Europe/Moscow, без перехода на летнее время
	openAt    = 10*60 + 30
	closeAt   = 19*60 + 30
)

func minutesOfDay(t time.Time) int {
	t = t.In(moscow)
	return t.Hour()*60 + t.Minute()
}

// timeNow — текущее время (отдельная переменная, чтобы проще тестировать).
var timeNow = time.Now

// customerWindowOpen — открыты ли мы для покупателя прямо сейчас.
func customerWindowOpen(now time.Time) bool {
	m := minutesOfDay(now)
	return m >= openAt && m < closeAt
}

// closedMessage — вежливый отказ без часов и слова «закрыт».
func closedMessage(now time.Time) string {
	if minutesOfDay(now) < openAt {
		return "Вернитесь позже."
	}
	return "Возвращайтесь завтра."
}
