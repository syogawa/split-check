(() => {
  const API_BASE = "/api/v1";
  const page = document.body.dataset.page;
  const roomId = document.body.dataset.roomId;
  const STORAGE_KEY = `splitbill_guest_${roomId}`;

  const getGuest = () => {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    } catch {
      return null;
    }
  };

  const setGuest = (guest) => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(guest));
  };

  async function initRoomPage() {
    const ownerEl = document.getElementById("owner-name");
    const totalEl = document.getElementById("total-amount");
    const itemsEl = document.getElementById("items-list");
    const chipsEl = document.getElementById("participants-chips");
    const owedEl = document.getElementById("my-owed");
    const payBtn = document.getElementById("go-to-pay-btn");
    const guestForm = document.getElementById("guest-form");
    const nameInput = document.getElementById("guest-name-input");
    const guestStatus = document.getElementById("guest-status");

    let guest = getGuest();
    let currentRoom = null;

    function updateGuestBanner() {
      if (guest) {
        guestStatus.textContent = `Активный участник: ${guest.name}`;
      } else {
        guestStatus.textContent = "Выберите имя или добавьте себя";
      }
    }

    guestForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const name = nameInput.value.trim();
      if (!name) return;

      const res = await fetch(`${API_BASE}/auth/guest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) return;

      guest = await res.json();
      setGuest(guest);
      nameInput.value = "";
      updateGuestBanner();
      if (currentRoom) renderRoom(currentRoom);
    });

    async function toggleClaim(itemId) {
      if (!guest) {
        guestStatus.textContent = "Сначала выберите имя или добавьте себя!";
        nameInput.focus();
        return;
      }

      const res = await fetch(`${API_BASE}/rooms/${roomId}/claim`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item_id: itemId,
          participant_id: guest.participant_id,
          participant_name: guest.name,
        }),
      });
      if (res.ok) {
        renderRoom(await res.json());
      }
    }

    function renderParticipants(room) {
      chipsEl.innerHTML = "";
      room.participants.forEach((p) => {
        const btn = document.createElement("button");
        btn.type = "button";
        const isActive = guest && guest.participant_id === p.id;
        btn.className = `chip${isActive ? " active" : ""}${p.is_paid ? " paid" : ""}`;
        btn.textContent = `${p.name} · ${p.total_owed.toFixed(0)} ₽`;
        btn.addEventListener("click", () => {
          guest = { participant_id: p.id, name: p.name };
          setGuest(guest);
          updateGuestBanner();
          renderRoom(room);
        });
        chipsEl.appendChild(btn);
      });
    }

    function renderRoom(room) {
      currentRoom = room;
      ownerEl.textContent = room.owner_name;
      totalEl.textContent = `${room.total_amount.toFixed(2)} ₽`;
      renderParticipants(room);

      const participantNames = Object.fromEntries(
        room.participants.map((p) => [p.id, p.name])
      );

      if (!room.items.length) {
        itemsEl.innerHTML = '<p class="muted">Чек ещё не загружен.</p>';
      } else {
        itemsEl.innerHTML = "";
        room.items.forEach((item) => {
          const isClaimed = guest && item.claimed_by.includes(guest.participant_id);
          const who = item.claimed_by
            .map((id) => participantNames[id] || id)
            .join(", ");
          const row = document.createElement("div");
          row.className = `item-row${isClaimed ? " claimed" : ""}`;
          row.innerHTML = `
            <div>
              <div class="item-title">${item.name}</div>
              <div class="muted small">${item.quantity} × ${item.price.toFixed(2)} ₽${
            who ? ` · ${who}` : " · никто не выбрал"
          }</div>
            </div>
            <div class="item-price">${(item.price * item.quantity).toFixed(2)} ₽</div>
          `;
          row.addEventListener("click", () => toggleClaim(item.id));
          itemsEl.appendChild(row);
        });
      }

      const me = guest
        ? room.participants.find((p) => p.id === guest.participant_id)
        : null;
      const owed = me ? me.total_owed : 0;
      owedEl.textContent = `${owed.toFixed(2)} ₽`;

      if (guest && owed > 0) {
        payBtn.href = `/r/${roomId}/pay/${encodeURIComponent(guest.participant_id)}`;
        payBtn.classList.remove("disabled");
      } else {
        payBtn.href = "#";
        payBtn.classList.add("disabled");
      }
    }

    async function refreshRoom() {
      const res = await fetch(`${API_BASE}/rooms/${roomId}`);
      if (res.ok) {
        renderRoom(await res.json());
      }
    }

    updateGuestBanner();
    await refreshRoom();
  }

  async function initPaymentPage() {
    const participantId = document.body.dataset.participantId;
    const nameEl = document.getElementById("pay-participant-name");
    const amountEl = document.getElementById("pay-amount");
    const badgeEl = document.getElementById("pay-status-badge");
    const qrImg = document.getElementById("qr-image");
    const confirmBtn = document.getElementById("confirm-pay-btn");

    const res = await fetch(
      `${API_BASE}/rooms/${roomId}/pay/${encodeURIComponent(participantId)}`
    );
    if (!res.ok) {
      window.location.href = `/r/${roomId}`;
      return;
    }
    const data = await res.json();
    nameEl.textContent = data.participant_name;
    amountEl.textContent = `${data.amount.toFixed(2)} ₽`;
    badgeEl.textContent = data.is_paid ? "Оплачено" : "Ожидает оплаты";
    qrImg.src = `data:image/png;base64,${data.qr_code_base64}`;

    confirmBtn.addEventListener("click", async () => {
      confirmBtn.disabled = true;
      const confirmRes = await fetch(
        `${API_BASE}/rooms/${roomId}/pay/${encodeURIComponent(participantId)}/confirm`,
        { method: "POST" }
      );
      if (confirmRes.ok) {
        window.location.href = `/r/${roomId}/success`;
      } else {
        confirmBtn.disabled = false;
      }
    });
  }

  if (page === "room") {
    initRoomPage();
  } else if (page === "payment") {
    initPaymentPage();
  }
})();
