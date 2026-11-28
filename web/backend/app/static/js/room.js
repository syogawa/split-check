(() => {
  "use strict";

  const API_BASE = "/api/v1";
  const page = document.body.dataset.page;
  const roomId = document.body.dataset.roomId;
  const STORAGE_KEY = `splitbill_guest_${roomId}`;

  function getGuest() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.participant_id || !parsed.name) return null;
      return parsed;
    } catch {
      return null;
    }
  }

  function setGuest(guest) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(guest));
      return true;
    } catch {
      return false;
    }
  }

  function clearGuest() {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Браузер может запретить localStorage — продолжаем без сохранения.
    }
  }

  function showError(element, message) {
    if (!element) return;
    element.textContent = message || "";
    element.hidden = !message;
  }

  function formatMoney(value) {
    const number = Number(value);
    return `${(Number.isFinite(number) ? number : 0).toFixed(2)} ₽`;
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
      const entities = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      };
      return entities[char];
    });
  }

  async function apiFetch(path, options = {}) {
    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
          "Content-Type": "application/json",
          ...(options.headers || {}),
        },
      });
    } catch {
      throw new Error("Нет связи с сервером. Проверьте подключение и попробуйте ещё раз.");
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      // Пустой или не-JSON ответ обрабатываем ниже.
    }

    if (!response.ok) {
      const detail = data && data.detail;
      if (typeof detail === "string" && detail) {
        throw new Error(detail);
      }
      if (Array.isArray(detail) && detail.length && detail[0] && detail[0].msg) {
        throw new Error(detail[0].msg);
      }
      throw new Error(`Сервер вернул ошибку ${response.status}. Попробуйте ещё раз.`);
    }
    return data;
  }

  async function copyCurrentLink(statusElement) {
    if (!statusElement) return;
    const link = window.location.href.split("#")[0];
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(link);
      } else {
        const textarea = document.createElement("textarea");
        textarea.value = link;
        textarea.setAttribute("readonly", "");
        textarea.style.position = "fixed";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.select();
        const copied = document.execCommand("copy");
        document.body.removeChild(textarea);
        if (!copied) throw new Error("copy failed");
      }
      statusElement.textContent = "Ссылка скопирована — отправьте её гостям или организатору.";
      statusElement.className = "copy-status ok";
    } catch {
      statusElement.textContent =
        "Не удалось скопировать автоматически. Скопируйте адрес из строки браузера.";
      statusElement.className = "copy-status error-text";
    }
  }

  function initCopyLink() {
    const button = document.getElementById("copy-link-btn");
    const statusElement = document.getElementById("copy-status");
    if (button && statusElement) {
      button.addEventListener("click", () => void copyCurrentLink(statusElement));
    }
  }

  async function initRoomPage() {
    const ownerEl = document.getElementById("owner-name");
    const totalEl = document.getElementById("total-amount");
    const itemsEl = document.getElementById("items-list");
    const chipsEl = document.getElementById("participants-chips");
    const owedEl = document.getElementById("my-owed");
    const payBtn = document.getElementById("go-to-pay-btn");
    const guestForm = document.getElementById("guest-form");
    const nameInput = document.getElementById("guest-name-input");
    const saveGuestBtn = document.getElementById("save-guest-btn");
    const guestStatus = document.getElementById("guest-status");
    const guestError = document.getElementById("guest-error");
    const roomError = document.getElementById("room-error");

    let guest = getGuest();
    let currentRoom = null;
    let busy = false;

    function setBusy(value) {
      busy = value;
      itemsEl.classList.toggle("is-busy", busy);
      itemsEl.setAttribute("aria-busy", String(busy));
      saveGuestBtn.disabled = busy;
    }

    function updateGuestBanner() {
      if (guest) {
        guestStatus.textContent = `Вы: ${guest.name} · ID сохранён в браузере`;
        guestStatus.title = guest.participant_id;
      } else {
        guestStatus.textContent = "Введите имя — участник создастся сразу";
        guestStatus.removeAttribute("title");
      }
    }

    function updatePayButton(room) {
      const me = guest
        ? room.participants.find((participant) => participant.id === guest.participant_id)
        : null;
      const owed = me ? me.total_owed : 0;
      owedEl.textContent = formatMoney(owed);

      if (guest && owed > 0) {
        payBtn.href = `/r/${roomId}/pay/${encodeURIComponent(guest.participant_id)}`;
        payBtn.classList.remove("disabled");
        payBtn.setAttribute("aria-disabled", "false");
      } else {
        payBtn.href = "#";
        payBtn.classList.add("disabled");
        payBtn.setAttribute("aria-disabled", "true");
      }
    }

    function renderParticipants(room) {
      chipsEl.innerHTML = "";
      room.participants.forEach((participant) => {
        const button = document.createElement("button");
        button.type = "button";
        const isOwner = participant.id.startsWith("owner-");
        const isActive = Boolean(guest && guest.participant_id === participant.id);
        button.className = `chip${isActive ? " active" : ""}`;
        button.textContent = `${participant.name}${isOwner ? " (организатор)" : ""} · ${formatMoney(participant.total_owed)}`;
        if (isOwner) {
          button.disabled = true;
          button.setAttribute("aria-disabled", "true");
        } else {
          button.addEventListener("click", () => {
            if (busy) return;
            guest = { participant_id: participant.id, name: participant.name };
            if (!setGuest(guest)) {
              showError(guestError, "Не удалось сохранить участника в браузере.");
            }
            updateGuestBanner();
            renderRoom(currentRoom);
          });
        }
        chipsEl.appendChild(button);
      });
    }

    function renderRoom(room) {
      if (!room) return;
      currentRoom = room;
      ownerEl.textContent = room.owner_name;
      totalEl.textContent = formatMoney(room.total_amount);
      renderParticipants(room);

      const participantNames = Object.fromEntries(
        room.participants.map((participant) => [participant.id, participant.name])
      );

      if (!room.items.length) {
        itemsEl.innerHTML =
          '<p class="muted">Чек ещё не загружен. Организатор может добавить позиции в приложении.</p>';
      } else {
        itemsEl.innerHTML = "";
        room.items.forEach((item) => {
          const claimedByMe = Boolean(
            guest && item.claimed_by.includes(guest.participant_id)
          );
          const claimedCount = item.claimed_by.length;
          const claimants = item.claimed_by
            .map((id) => participantNames[id] || "Участник")
            .join(", ");

          const badge = claimedCount
            ? `<span class="taken-badge">${
                claimedByMe ? "Разобрана · вы выбрали" : "Уже разобрана"
              }</span>`
            : '<span class="free-badge">Свободна</span>';
          const meta = [
            `Количество: ${item.quantity} шт.`,
            `Цена: ${formatMoney(item.price)}`,
            claimants ? `Выбрали: ${escapeHtml(claimants)}` : "Никто не выбрал",
          ].join(" · ");

          const row = document.createElement("button");
          row.type = "button";
          row.className = `item-row${claimedByMe ? " mine" : ""}${claimedCount ? " taken" : ""}`;
          row.setAttribute("aria-pressed", claimedByMe ? "true" : "false");
          row.setAttribute(
            "aria-label",
            `${item.name}. ${meta}. ${claimedByMe ? "Нажмите, чтобы снять выбор" : "Нажмите, чтобы выбрать"}`
          );
          row.innerHTML = `
            <span class="item-main">
              <span class="item-title">${escapeHtml(item.name)}</span>
              <span class="item-meta">${meta}</span>
              ${badge}
            </span>
            <span class="item-price">${formatMoney(item.price * item.quantity)}</span>
          `;
          row.addEventListener("click", () => void toggleClaim(item.id));
          itemsEl.appendChild(row);
        });
      }

      updatePayButton(room);
    }

    async function toggleClaim(itemId) {
      if (!guest) {
        showError(guestError, "Сначала введите имя и нажмите «Войти».");
        nameInput.focus();
        return;
      }
      if (busy) return;

      setBusy(true);
      showError(roomError, null);
      try {
        const updated = await apiFetch(
          `/rooms/${encodeURIComponent(roomId)}/claim`,
          {
            method: "POST",
            body: JSON.stringify({
              item_id: itemId,
              participant_id: guest.participant_id,
              participant_name: guest.name,
            }),
          }
        );
        renderRoom(updated);
      } catch (error) {
        showError(roomError, error.message);
      } finally {
        setBusy(false);
      }
    }

    async function refreshRoom() {
      showError(roomError, null);
      try {
        const room = await apiFetch(`/rooms/${encodeURIComponent(roomId)}`);
        if (guest && !room.participants.some((p) => p.id === guest.participant_id)) {
          clearGuest();
          guest = null;
          updateGuestBanner();
          showError(guestError, "Сохранённый участник не найден. Введите имя ещё раз.");
        }
        renderRoom(room);
      } catch (error) {
        showError(roomError, error.message);
        itemsEl.innerHTML = '<p class="muted">Не удалось загрузить позиции.</p>';
        updatePayButton({ participants: [] });
      }
    }

    guestForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const name = nameInput.value.trim();
      if (!name) {
        showError(guestError, "Введите имя, чтобы войти в комнату.");
        return;
      }
      if (busy) return;

      setBusy(true);
      showError(guestError, null);
      try {
        const created = await apiFetch("/auth/guest", {
          method: "POST",
          body: JSON.stringify({ room_id: roomId, name }),
        });
        guest = { participant_id: created.participant_id, name: created.name };
        if (!setGuest(guest)) {
          showError(guestError, "ID участника не сохранён в браузере — выбор может сброситься.");
        }
        nameInput.value = "";
        updateGuestBanner();
        await refreshRoom();
      } catch (error) {
        showError(guestError, error.message);
      } finally {
        setBusy(false);
      }
    });

    updateGuestBanner();
    await refreshRoom();
  }

  initCopyLink();
  if (page === "room") {
    void initRoomPage();
  }
})();
