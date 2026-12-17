package main

import (
	"context"
	"encoding/json"
	"fmt"
	"html/template"
	"io"
	"log"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strconv"
	"strings"
	"time"
)

var phoneRE = regexp.MustCompile(`^[+0-9 ()-]{7,25}$`)

var requestTmpl = `<main class="page-wrap"><div class="container"><h1 class="page-title">Корзина и заявка</h1>
<div class="quote-layout"><div><h2>Ваш выбор</h2><div id="request-items"></div><a href="/catalog/">Продолжить покупки ↗</a></div>
<form id="site-order-form" class="quote-form"><h2>Оформить заявку</h2><p>Перед покупкой менеджер подтвердит цену, наличие и доставку. Оплачивать на сайте ничего не нужно.</p>
<fieldset class="quote-delivery"><legend>Как получить заказ</legend>
<label><input type="radio" name="delivery_method" value="pickup" checked><span>Самовывоз</span></label>
<label><input type="radio" name="delivery_method" value="courier"><span>Курьер</span></label>
<label><input type="radio" name="delivery_method" value="taxi"><span>Такси</span></label>
<label><input type="radio" name="delivery_method" value="cdek"><span>СДЭК</span></label></fieldset>
<label>Город и адрес доставки <span class="quote-form__hint">Для самовывоза не требуется</span><textarea name="delivery_address" rows="2" placeholder="Город, улица, дом, квартира или пункт СДЭК"></textarea></label>
<label>Ваше имя<input required name="customer_name" autocomplete="name"></label>
<label>Телефон<input required type="tel" name="customer_phone" autocomplete="tel" placeholder="+7 999 123 45 67"></label>
<label>Telegram, если удобно<input name="customer_telegram" placeholder="@username"></label>
<label>Комментарий к заказу<textarea name="customer_comment" rows="2"></textarea></label>
<input class="website-trap" name="website" tabindex="-1" autocomplete="off">
<button class="button" type="submit">Отправить заявку ↗</button><p id="order-result" role="status"></p>
<small>Отправляя заявку, вы соглашаетесь на обработку контактных данных для ответа по заказу.</small></form></div></div></main>`

func requestPage(w http.ResponseWriter, r *http.Request) {
	render(w, r, "Корзина и заявка", template.HTML(requestTmpl))
}

type orderRequest struct {
	RequestID string `json:"request_id"`
	Items     []struct {
		ID       int64 `json:"id"`
		Quantity int   `json:"quantity"`
	} `json:"items"`
	Name     string `json:"name"`
	Phone    string `json:"phone"`
	Telegram string `json:"telegram"`
	Delivery string `json:"delivery_method"`
	Address  string `json:"delivery_address"`
	Comment  string `json:"comment"`
	Website  string `json:"website"`
}

func validOrder(b orderRequest) bool {
	if len(b.RequestID) < 16 || len(b.RequestID) > 64 || len(b.Items) == 0 || len(b.Items) > 50 || b.Website != "" {
		return false
	}
	if len(strings.TrimSpace(b.Name)) < 2 || len(b.Name) > 200 || !phoneRE.MatchString(strings.TrimSpace(b.Phone)) {
		return false
	}
	if len(b.Telegram) > 200 || len(b.Comment) > 2000 || len(b.Address) > 500 {
		return false
	}
	switch b.Delivery {
	case "pickup", "courier", "taxi", "cdek":
	default:
		return false
	}
	if b.Delivery != "pickup" && len(strings.TrimSpace(b.Address)) < 5 {
		return false
	}
	for _, it := range b.Items {
		if it.ID <= 0 || it.Quantity < 1 || it.Quantity > 99 {
			return false
		}
	}
	return true
}

func placeOrder(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		w.WriteHeader(http.StatusMethodNotAllowed)
		return
	}
	if origin := r.Header.Get("Origin"); origin != "" {
		u, err := url.Parse(origin)
		if err != nil || u.Host != r.Host || (u.Scheme != "https" && u.Hostname() != "127.0.0.1") {
			w.WriteHeader(http.StatusForbidden)
			return
		}
	}
	var body orderRequest
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 32<<10))
	if dec.Decode(&body) != nil || !validOrder(body) {
		jsonReply(w, 400, map[string]any{"ok": false, "message": "Проверьте корзину и контактные данные."})
		return
	}
	var existing int64
	if err := pool.QueryRow(r.Context(), `SELECT id FROM sales.orders WHERE client_request_id=$1`, body.RequestID).Scan(&existing); err == nil {
		jsonReply(w, 200, map[string]any{"ok": true, "order_id": existing})
		return
	}
	resolved := make([]product, 0, len(body.Items))
	total := int64(0)
	for _, item := range body.Items {
		rows, err := pool.Query(r.Context(), productSelect+` AND p.wp_id=$1`, item.ID)
		if err != nil {
			jsonReply(w, 503, map[string]any{"ok": false, "message": "Не удалось проверить товар."})
			return
		}
		if !rows.Next() {
			rows.Close()
			jsonReply(w, 409, map[string]any{"ok": false, "message": "Товар больше не доступен. Обновите корзину."})
			return
		}
		p, err := scanProduct(rows)
		rows.Close()
		if err != nil {
			jsonReply(w, 503, map[string]any{"ok": false, "message": "Не удалось проверить товар."})
			return
		}
		resolved = append(resolved, p)
		total += p.Price * int64(item.Quantity)
	}
	tx, err := pool.Begin(r.Context())
	if err != nil {
		jsonReply(w, 503, map[string]any{"ok": false})
		return
	}
	defer tx.Rollback(r.Context())
	var customerID, orderID int64
	err = tx.QueryRow(r.Context(), `INSERT INTO sales.customers(phone,name) VALUES($1,$2) RETURNING id`, strings.TrimSpace(body.Phone), strings.TrimSpace(body.Name)).Scan(&customerID)
	if err == nil {
		err = tx.QueryRow(r.Context(), `INSERT INTO sales.orders
		(customer_id,status,total_rub,source,contact_telegram,delivery_method,delivery_address,customer_comment,payment_method,client_request_id)
		VALUES($1,'new',$2,'website',$3,$4,$5,$6,'cash_on_delivery',$7)
		ON CONFLICT (client_request_id) WHERE client_request_id IS NOT NULL DO NOTHING RETURNING id`,
			customerID, total, strings.TrimSpace(body.Telegram), body.Delivery, strings.TrimSpace(body.Address), strings.TrimSpace(body.Comment), body.RequestID).Scan(&orderID)
	}
	if err != nil {
		// Другой запрос мог сохранить заявку с тем же идентификатором.
		tx.Rollback(r.Context())
		if pool.QueryRow(r.Context(), `SELECT id FROM sales.orders WHERE client_request_id=$1`, body.RequestID).Scan(&existing) == nil {
			jsonReply(w, 200, map[string]any{"ok": true, "order_id": existing})
			return
		}
		log.Printf("order insert: %v", err)
		jsonReply(w, 503, map[string]any{"ok": false, "message": "Не удалось сохранить заявку."})
		return
	}
	for i, p := range resolved {
		_, err = tx.Exec(r.Context(), `INSERT INTO sales.order_items(order_id,wp_product_id,display_name,price_rub,qty)
			VALUES($1,$2,$3,$4,$5)`, orderID, p.ID, p.Title, p.Price, body.Items[i].Quantity)
		if err != nil {
			log.Printf("order items: %v", err)
			jsonReply(w, 503, map[string]any{"ok": false})
			return
		}
	}
	_, err = tx.Exec(r.Context(), `INSERT INTO site.notification_outbox(order_id) VALUES($1)`, orderID)
	if err == nil {
		err = tx.Commit(r.Context())
	}
	if err != nil {
		log.Printf("order commit: %v", err)
		jsonReply(w, 503, map[string]any{"ok": false})
		return
	}
	jsonReply(w, 200, map[string]any{"ok": true, "order_id": orderID, "total": total,
		"message": "Заявка принята. Менеджер подтвердит цену и наличие."})
}

func notificationWorker(ctx context.Context) {
	ticker := time.NewTicker(5 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			sendPendingNotification(ctx)
		}
	}
}

func sendPendingNotification(ctx context.Context) {
	token := env("PRICEBOT_TOKEN", os.Getenv("BOT_TOKEN"))
	if token == "" {
		return
	}
	tx, err := pool.Begin(ctx)
	if err != nil {
		return
	}
	defer tx.Rollback(ctx)
	var outboxID, orderID int64
	var attempts int
	err = tx.QueryRow(ctx, `SELECT id,order_id,attempts FROM site.notification_outbox
		WHERE sent_at IS NULL AND next_attempt_at<=now() ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED`).Scan(&outboxID, &orderID, &attempts)
	if err != nil {
		return
	}
	var phone, delivery, address string
	err = tx.QueryRow(ctx, `SELECT COALESCE(c.phone,''),o.delivery_method,o.delivery_address
		FROM sales.orders o JOIN sales.customers c ON c.id=o.customer_id WHERE o.id=$1`, orderID).Scan(&phone, &delivery, &address)
	if err != nil {
		return
	}
	rows, err := tx.Query(ctx, `SELECT display_name,qty FROM sales.order_items WHERE order_id=$1`, orderID)
	if err != nil {
		return
	}
	var lines []string
	for rows.Next() {
		var name string
		var qty int
		if rows.Scan(&name, &qty) == nil {
			lines = append(lines, fmt.Sprintf("• %s ×%d", name, qty))
		}
	}
	rows.Close()
	message := fmt.Sprintf("🛒 Заявка №%d (с сайта)\n%s\n☎ %s\nДоставка: %s %s", orderID, strings.Join(lines, "\n"), phone, delivery, address)
	chatID := env("ADMIN_CHAT_ID", "297946910")
	form := url.Values{"chat_id": {chatID}, "text": {message}}
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, "https://api.telegram.org/bot"+token+"/sendMessage", strings.NewReader(form.Encode()))
	if err != nil {
		return
	}
	request.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	client := &http.Client{Timeout: 8 * time.Second}
	resp, err := client.Do(request)
	result := ""
	if err != nil {
		result = err.Error()
	} else {
		io.Copy(io.Discard, resp.Body)
		resp.Body.Close()
		if resp.StatusCode >= 300 {
			result = "HTTP " + strconv.Itoa(resp.StatusCode)
		}
	}
	if result == "" {
		_, err = tx.Exec(ctx, `UPDATE site.notification_outbox SET sent_at=now(),attempts=attempts+1,last_error='' WHERE id=$1`, outboxID)
	} else {
		delay := time.Duration(attempts+1) * 5 * time.Minute
		if delay > time.Hour {
			delay = time.Hour
		}
		_, err = tx.Exec(ctx, `UPDATE site.notification_outbox SET attempts=attempts+1,last_error=$2,next_attempt_at=now()+$3::interval WHERE id=$1`, outboxID, result, delay.String())
		log.Printf("notification %d retry: %s", orderID, result)
	}
	if err == nil {
		tx.Commit(ctx)
	}
}
