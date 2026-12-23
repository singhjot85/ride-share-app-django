package com.partload.driver.data.remote

import android.content.SharedPreferences
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import javax.inject.Inject
import javax.inject.Singleton

/**
 * The backend attaches the JWT as cookies, so OkHttp must keep and resend them.
 * Cookies are saved in the same encrypted preferences as the old token store, so they
 * survive app restarts and are never written in plain text.
 */
@Singleton
class PersistentCookieJar @Inject constructor(
    private val prefs: SharedPreferences,
) : CookieJar {

    private val json = Json { ignoreUnknownKeys = true }
    private val lock = Any()
    private val store: MutableList<Cookie> = load()

    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        synchronized(lock) {
            val now = System.currentTimeMillis()
            for (c in cookies) {
                store.removeAll { it.name == c.name && it.domain == c.domain && it.path == c.path }
                if (c.expiresAt > now) store.add(c) // an already-expired cookie means "delete"
            }
            persist()
        }
    }

    override fun loadForRequest(url: HttpUrl): List<Cookie> = synchronized(lock) {
        val now = System.currentTimeMillis()
        if (store.removeAll { it.expiresAt <= now }) persist()
        store.filter { it.matches(url) }
    }

    /** True while at least one unexpired cookie is held. */
    fun hasSession(): Boolean = synchronized(lock) {
        val now = System.currentTimeMillis()
        store.any { it.expiresAt > now }
    }

    fun clear() {
        synchronized(lock) {
            store.clear()
            persist()
        }
    }

    private fun persist() {
        val data = store.map { StoredCookie.from(it) }
        prefs.edit()
            .putString(KEY_COOKIES, json.encodeToString(ListSerializer(StoredCookie.serializer()), data))
            .apply()
    }

    private fun load(): MutableList<Cookie> = try {
        prefs.getString(KEY_COOKIES, null)
            ?.let { json.decodeFromString(ListSerializer(StoredCookie.serializer()), it) }
            ?.map { it.toCookie() }
            ?.toMutableList()
            ?: mutableListOf()
    } catch (e: Exception) {
        mutableListOf()
    }

    @Serializable
    private data class StoredCookie(
        val name: String,
        val value: String,
        val expiresAt: Long,
        val domain: String,
        val path: String,
        val secure: Boolean,
        val httpOnly: Boolean,
        val hostOnly: Boolean,
    ) {
        fun toCookie(): Cookie = Cookie.Builder()
            .name(name)
            .value(value)
            .expiresAt(expiresAt)
            .path(path)
            .apply { if (hostOnly) hostOnlyDomain(domain) else domain(domain) }
            .apply { if (secure) secure() }
            .apply { if (httpOnly) httpOnly() }
            .build()

        companion object {
            fun from(c: Cookie) = StoredCookie(
                name = c.name, value = c.value, expiresAt = c.expiresAt, domain = c.domain,
                path = c.path, secure = c.secure, httpOnly = c.httpOnly, hostOnly = c.hostOnly,
            )
        }
    }

    private companion object {
        const val KEY_COOKIES = "auth_cookies"
    }
}
