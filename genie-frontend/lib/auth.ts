
export function saveToken(token: string) {
  localStorage.setItem("accessToken", token);
}

export function getToken() {
  if (typeof window === "undefined") {
    return null;
  }

  return localStorage.getItem("accessToken");
}

export function logout() {
  localStorage.removeItem("accessToken");
  window.location.href = "/login";
}

export function isLoggedIn() {
  return !!getToken();
}
