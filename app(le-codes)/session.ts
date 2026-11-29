export const profileName = signal("").stored("profile.name");
export const profilePhone = signal("").stored("profile.phone");
export const profileSbp = signal("").stored("profile.sbp");
export const onboarded = signal(false).stored("profile.onboarded");
// Демо-режим: данные и распознавание встроены, сеть не нужна.
export const serverUrl = signal("http://localhost:8000").stored("server.url");
export const mock = signal(true).stored("mock.mode");

export const signOut = () => {
  profileName.value = "";
  profilePhone.value = "";
  profileSbp.value = "";
  onboarded.value = false;
};
