package main

import (
	"sync"
)

// ─── Состояние пользователя в памяти процесса ──────────────
// Ключ — telegram user id. После рестарта корзина пуста — принято.

const (
	maxCartLines    = 40 // как MAX_LINES старого cart.py
	maxCartQty      = 99
	checkoutPhone   = "phone"
	checkoutAddr    = "address"
	checkoutConfirm = "confirm"
)

type CartLine struct {
	VariantID int64
	Qty       int
}

type Session struct {
	Lang    string     // "ru" | "by"
	Cart    []CartLine // порядок добавления сохраняется
	Stage   string     // шаг оформления: "" / phone / address / confirm
	Phone   string
	Address string
}

type Sessions struct {
	mu sync.Mutex
	m  map[int64]*Session
}

func NewSessions() *Sessions { return &Sessions{m: map[int64]*Session{}} }

// get — сессия под блокировкой; m создаётся при первом обращении.
func (s *Sessions) get(uid int64) *Session {
	sess, ok := s.m[uid]
	if !ok {
		sess = &Session{Lang: langRU}
		s.m[uid] = sess
	}
	return sess
}

func (s *Sessions) With(uid int64, f func(*Session)) {
	s.mu.Lock()
	defer s.mu.Unlock()
	f(s.get(uid))
}

// Lang — текущий язык без изменения.
func (s *Sessions) Lang(uid int64) string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.get(uid).Lang
}

// ToggleLang — RU ⇄ BY, возвращает новый язык.
func (s *Sessions) ToggleLang(uid int64) string {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	if sess.Lang == langBY {
		sess.Lang = langRU
	} else {
		sess.Lang = langBY
	}
	return sess.Lang
}

// CartAdd — добавить позицию; false — корзина переполнена.
func (s *Sessions) CartAdd(uid int64, variantID int64) bool {
	if variantID <= 0 {
		return false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	for i := range sess.Cart {
		if sess.Cart[i].VariantID == variantID {
			if sess.Cart[i].Qty < maxCartQty {
				sess.Cart[i].Qty++
			}
			return true
		}
	}
	if len(sess.Cart) >= maxCartLines {
		return false
	}
	sess.Cart = append(sess.Cart, CartLine{VariantID: variantID, Qty: 1})
	return true
}

// CartChange — ±1 штука; на нуле строка уходит.
func (s *Sessions) CartChange(uid int64, variantID int64, step int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	for i := range sess.Cart {
		if sess.Cart[i].VariantID != variantID {
			continue
		}
		q := sess.Cart[i].Qty + step
		if q < 1 {
			sess.Cart = append(sess.Cart[:i], sess.Cart[i+1:]...)
		} else if q <= maxCartQty {
			sess.Cart[i].Qty = q
		}
		return
	}
}

func (s *Sessions) CartRemove(uid int64, variantID int64) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	for i := range sess.Cart {
		if sess.Cart[i].VariantID == variantID {
			sess.Cart = append(sess.Cart[:i], sess.Cart[i+1:]...)
			return
		}
	}
}

func (s *Sessions) CartClear(uid int64) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	sess.Cart = nil
	sess.Stage = ""
	sess.Phone = ""
	sess.Address = ""
}

// CartSnapshot — копия строк корзины и число штук.
func (s *Sessions) CartSnapshot(uid int64) ([]CartLine, int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	out := make([]CartLine, len(sess.Cart))
	copy(out, sess.Cart)
	count := 0
	for _, l := range sess.Cart {
		count += l.Qty
	}
	return out, count
}

// SetStage — шаг оформления и данные, собранные по пути.
func (s *Sessions) SetStage(uid int64, stage, phone, address string) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.get(uid)
	sess.Stage = stage
	if phone != "" {
		sess.Phone = phone
	}
	if address != "" {
		sess.Address = address
	}
}
