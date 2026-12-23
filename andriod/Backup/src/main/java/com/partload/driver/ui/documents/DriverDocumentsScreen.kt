package com.partload.driver.ui.documents

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.partload.driver.data.documents.DocumentType
import com.partload.driver.ui.components.DocumentUploadCard
import com.partload.driver.ui.components.PartLoadButton
import com.partload.driver.ui.components.StepProgress

/** Onboarding step 1 of 2: driver documents (Aadhaar card + driving license). */
@Composable
fun DriverDocumentsScreen(
    viewModel: DocumentsViewModel,
    onContinue: () -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .systemBarsPadding()
            .padding(24.dp),
    ) {
        Column(
            modifier = Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState()),
        ) {
            StepProgress(current = 1, total = 2)
            Spacer(Modifier.height(24.dp))

            Text(
                "STEP 1 OF 2",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.primary,
            )
            Spacer(Modifier.height(4.dp))
            Text("Driver documents", style = MaterialTheme.typography.headlineMedium)
            Spacer(Modifier.height(8.dp))
            Text(
                "Upload clear PDFs of your Aadhaar card and driving license.",
                style = MaterialTheme.typography.bodyMedium,
            )
            Spacer(Modifier.height(24.dp))

            Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                DocumentType.driverDocuments.forEach { type ->
                    DocumentUploadCard(
                        title = type.title,
                        subtitle = type.subtitle,
                        icon = type.icon,
                        fileName = state.documents[type]?.fileName,
                        onPicked = { uri, name -> viewModel.onDocumentPicked(type, uri, name) },
                        onRemove = { viewModel.onDocumentRemoved(type) },
                    )
                }
            }
        }

        Spacer(Modifier.height(16.dp))
        PartLoadButton(
            onClick = onContinue,
            enabled = state.driverDocsComplete,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("Continue")
        }
    }
}
