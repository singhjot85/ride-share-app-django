package com.partload.driver.data.documents

import android.net.Uri

/** A file the driver picked from the device (image or PDF), not yet sent to the server. */
data class UploadedDocument(
    val uri: Uri,
    val fileName: String,
)
