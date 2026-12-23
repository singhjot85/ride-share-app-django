package com.partload.driver.di

import com.partload.driver.data.documents.DocumentRepository
import com.partload.driver.data.documents.RemoteDocumentRepository
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
abstract class DocumentModule {
    @Binds
    @Singleton
    abstract fun bindDocumentRepository(impl: RemoteDocumentRepository): DocumentRepository
}
