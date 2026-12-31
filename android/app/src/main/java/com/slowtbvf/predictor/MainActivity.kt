package com.slowtbvf.predictor

import android.net.Uri
import android.graphics.Bitmap
import android.os.Bundle
import android.content.ContentResolver
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.work.*
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.util.concurrent.TimeUnit

private val Navy = Color(0xFF080D17)
private val Surface = Color(0xFF121B2A)
private val Green = Color(0xFF44D38A)
private val Gold = Color(0xFFFFCC66)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        SyncWorker.schedule(this)
        setContent { SlowtApp() }
    }
}

data class FixtureUi(
    val id: String, val league: String, val home: String, val away: String,
    val kickoff: String, val source: String
)

@Composable
fun SlowtApp() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf("Upcoming") }
    var fixtures by remember { mutableStateOf<List<FixtureUi>>(emptyList()) }
    var predictions by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
    var status by remember { mutableStateOf("Connecting to backend…") }
    var ocrText by remember { mutableStateOf("") }
    var pickedUri by remember { mutableStateOf<Uri?>(null) }
    var csvUri by remember { mutableStateOf<Uri?>(null) }
    var leagueInput by remember { mutableStateOf("") }
    var homeInput by remember { mutableStateOf("") }
    var awayInput by remember { mutableStateOf("") }
    var kickoffInput by remember { mutableStateOf("") }
    val preferences = remember { context.getSharedPreferences("slowt-settings", 0) }
    var apiBase by remember {
        mutableStateOf(preferences.getString("api_base", BuildConfig.API_BASE_URL) ?: BuildConfig.API_BASE_URL)
    }
    var token by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }

    suspend fun refresh() {
        try {
            val payload = apiRequest(apiBase, "/api/matches/upcoming")
            val array = JSONArray(payload)
            fixtures = (0 until array.length()).map { i ->
                val f = array.getJSONObject(i)
                FixtureUi(f.getString("id"), f.getString("league"), f.getString("home_team"),
                    f.getString("away_team"), f.optString("kickoff_lagos", f.getString("kickoff")),
                    f.optString("source", "unknown"))
            }
            val sync = JSONObject(apiRequest(apiBase, "/api/data/sync-status"))
            status = "Sync: ${sync.optString("status")} · ${sync.optString("message")}"
        } catch (e: Exception) {
            status = "Backend unavailable: ${e.message ?: "connection failed"}"
        }
    }

    val imagePicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
        if (uri != null) {
            pickedUri = uri
            val image = InputImage.fromFilePath(context, uri)
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS).process(image)
                .addOnSuccessListener { recognized -> ocrText = recognized.text }
                .addOnFailureListener { status = "OCR failed: ${it.localizedMessage}" }
        }
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) { bitmap: Bitmap? ->
        if (bitmap != null) {
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
                .process(InputImage.fromBitmap(bitmap, 0))
                .addOnSuccessListener { recognized -> ocrText = recognized.text }
                .addOnFailureListener { status = "Camera OCR failed: ${it.localizedMessage}" }
        }
    }
    val csvPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        csvUri = uri
    }
    LaunchedEffect(Unit) { refresh() }

    MaterialTheme(colorScheme = darkColorScheme(
        background = Navy, surface = Surface, primary = Green, secondary = Gold,
        onBackground = Color.White, onSurface = Color.White
    )) {
        Scaffold(containerColor = Navy, bottomBar = {
            NavigationBar(containerColor = Surface) {
                listOf("Upcoming", "Upload", "History", "Stats", "Settings").forEach { label ->
                    NavigationBarItem(selected = page == label, onClick = { page = label },
                        icon = {}, label = { Text(label) })
                }
            }
        }) { padding ->
            Column(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
                Text("SLOWT-BVF", style = MaterialTheme.typography.headlineMedium, color = Green)
                Text("Virtual football · statistical estimates, not guarantees", color = Gold)
                Spacer(Modifier.height(12.dp))
                when (page) {
                    "Upcoming" -> {
                        Text(status, style = MaterialTheme.typography.bodySmall)
                        Button(onClick = { scope.launch { refresh() } }) { Text("Refresh fixtures") }
                        if (fixtures.isEmpty()) Text("No fixtures available. Add authorized data or import confirmed fixture data.")
                        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(fixtures) { f ->
                                Card(colors = CardDefaults.cardColors(containerColor = Surface)) {
                                    Column(Modifier.fillMaxWidth().padding(14.dp)) {
                                        Text(f.league, color = Gold)
                                        Text("${f.home}  vs  ${f.away}", style = MaterialTheme.typography.titleMedium)
                                        Text("${f.kickoff} · Source: ${f.source}", style = MaterialTheme.typography.bodySmall)
                                        Button(onClick = {
                                            scope.launch {
                                                predictions = predictions + (f.id to try {
                                                    apiRequest(apiBase, "/api/predictions/generate?fixture_id=${java.net.URLEncoder.encode(f.id, "UTF-8")}",
                                                        "POST", token = token)
                                                } catch (e: Exception) { e.message ?: "Prediction failed" })
                                            }
                                        }) { Text("Calculate prediction") }
                                        predictions[f.id]?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                                    }
                                }
                            }
                        }
                    }
                    "Upload" -> {
                        Column(
                            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text("Choose a screenshot. On-device OCR never saves or invents fixtures.")
                            Button(onClick = { imagePicker.launch("image/*") }) { Text("Choose screenshot") }
                            Button(onClick = { camera.launch(null) }) { Text("Capture with camera") }
                            Button(onClick = {
                                val uri = pickedUri
                                scope.launch {
                                    status = try {
                                        if (uri == null) error("Choose a gallery image before uploading")
                                        if (token.isBlank()) error("Sign in under Settings before upload")
                                        uploadScreenshot(apiBase, uri, context.contentResolver, token)
                                    } catch (e: Exception) { "Upload failed: ${e.message}" }
                                }
                            }) { Text("Upload selected image") }
                            OutlinedTextField(value = ocrText, onValueChange = { ocrText = it },
                                modifier = Modifier.fillMaxWidth(), minLines = 3,
                                label = { Text("Review and correct recognized text") })
                            Button(onClick = {
                                scope.launch {
                                    status = try {
                                        apiRequest(apiBase, "/api/ocr/extract", "POST",
                                            JSONObject().put("text", ocrText).toString())
                                    } catch (e: Exception) { "OCR parse failed: ${e.message}" }
                                }
                            }) { Text("Extract candidate fixtures") }
                            Text(status, style = MaterialTheme.typography.bodySmall)
                            Text("Import confirmed fixture CSV", color = Gold)
                            Text("Required columns: fixture_id, league, home_team, away_team, kickoff. Times must include an offset.")
                            Button(onClick = {
                                csvPicker.launch(arrayOf("text/csv", "text/comma-separated-values", "application/vnd.ms-excel"))
                            }) { Text(if (csvUri == null) "Choose CSV file" else "Choose another CSV") }
                            Button(onClick = {
                                scope.launch {
                                    status = try {
                                        val uri = csvUri ?: error("Choose a CSV file first")
                                        if (token.isBlank()) error("Sign in under Settings before importing")
                                        uploadFixtureCsv(apiBase, uri, context.contentResolver, token)
                                    } catch (e: Exception) { "CSV import failed: ${e.message}" }
                                }
                            }) { Text("Import confirmed fixtures") }
                            Text("Or enter one confirmed fixture", color = Gold)
                            OutlinedTextField(leagueInput, { leagueInput = it }, label = { Text("League") })
                            OutlinedTextField(homeInput, { homeInput = it }, label = { Text("Home team") })
                            OutlinedTextField(awayInput, { awayInput = it }, label = { Text("Away team") })
                            OutlinedTextField(kickoffInput, { kickoffInput = it },
                                label = { Text("Kickoff ISO-8601 with offset, e.g. 2026-04-15T20:30:00+01:00") })
                            Button(onClick = {
                                scope.launch {
                                    status = try {
                                        if (token.isBlank()) error("Sign in under Settings before saving")
                                        val id = UUID.randomUUID().toString()
                                        apiRequest(apiBase, "/api/fixtures", "POST", JSONObject()
                                            .put("id", id).put("league", leagueInput).put("home_team", homeInput)
                                            .put("away_team", awayInput).put("kickoff", kickoffInput)
                                            .put("source", if (pickedUri == null) "manual" else "user_screenshot").toString(), token)
                                        "Fixture $id saved after your confirmation."
                                    } catch (e: Exception) { "Fixture not saved: ${e.message}" }
                                }
                            }) { Text("Save confirmed fixture") }
                        }
                    }
                    "History" -> {
                        var result by remember { mutableStateOf("Sign in under Settings to view your history.") }
                        Button(onClick = { scope.launch {
                            result = try { apiRequest(apiBase, "/api/predictions/history", token = token) }
                            catch (e: Exception) { e.message ?: "Could not load history" }
                        } }) { Text("Load prediction history") }
                        Text(result)
                    }
                    "Stats" -> {
                        var result by remember { mutableStateOf("Sign in to load performance metrics.") }
                        Button(onClick = { scope.launch {
                            result = try { apiRequest(apiBase, "/api/predictions/performance", token = token) }
                            catch (e: Exception) { e.message ?: "Could not load metrics" }
                        } }) { Text("Load model performance") }
                        Text(result)
                    }
                    "Settings" -> {
                        OutlinedTextField(apiBase, {
                            apiBase = it
                            preferences.edit().putString("api_base", it).apply()
                        }, label = { Text("Backend URL") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(email, { email = it }, label = { Text("Email") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(password, { password = it }, label = { Text("Password (10+ characters)") }, modifier = Modifier.fillMaxWidth())
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { scope.launch {
                                try { token = auth(apiBase, "/api/auth/register", email, password); status = "Account registered" }
                                catch (e: Exception) { status = e.message ?: "Registration failed" }
                            } }) { Text("Register") }
                            Button(onClick = { scope.launch {
                                try { token = auth(apiBase, "/api/auth/login", email, password); status = "Signed in" }
                                catch (e: Exception) { status = e.message ?: "Sign in failed" }
                            } }) { Text("Sign in") }
                        }
                        Text(if (token.isBlank()) "Not signed in" else "Signed in · token stored for this session")
                        Text("About: virtual football probability estimates. No guaranteed outcomes.")
                    }
                }
            }
        }
    }
}

private suspend fun apiRequest(base: String, path: String, method: String = "GET",
                               body: String? = null, token: String = ""): String =
    withContext(Dispatchers.IO) {
        val connection = (URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 8000
            readTimeout = 12000
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
            if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            if (body != null) connection.outputStream.use { it.write(body.toByteArray()) }
            val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
            val text = stream.bufferedReader().use { it.readText() }
            if (connection.responseCode !in 200..299) error("HTTP ${connection.responseCode}: $text")
            text
        } finally { connection.disconnect() }
    }

private suspend fun auth(base: String, path: String, email: String, password: String): String {
    val response = JSONObject(apiRequest(base, path, "POST",
        JSONObject().put("email", email).put("password", password).toString()))
    return response.getString("access_token")
}

private suspend fun uploadScreenshot(base: String, uri: Uri, resolver: ContentResolver, token: String): String =
    withContext(Dispatchers.IO) {
        val boundary = "SlowtBoundary${System.currentTimeMillis()}"
        val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: error("Unable to read selected image")
        val mime = resolver.getType(uri) ?: "image/jpeg"
        val connection = (URL(base.trimEnd('/') + "/api/screenshot/upload").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 8000
            readTimeout = 15000
            doOutput = true
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        }
        try {
            connection.outputStream.use { out ->
                out.write("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"screenshot\"\r\nContent-Type: $mime\r\n\r\n".toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
            val response = stream.bufferedReader().use { it.readText() }
            if (connection.responseCode !in 200..299) error("HTTP ${connection.responseCode}: $response")
            response
        } finally { connection.disconnect() }
    }

private suspend fun uploadFixtureCsv(base: String, uri: Uri, resolver: ContentResolver, token: String): String =
    withContext(Dispatchers.IO) {
        val boundary = "SlowtCsvBoundary${System.currentTimeMillis()}"
        val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: error("Unable to read selected CSV")
        if (bytes.size > 5_000_000) error("CSV exceeds the 5 MB limit")
        val connection = (URL(base.trimEnd('/') + "/api/fixtures/import").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 8000
            readTimeout = 20000
            doOutput = true
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        }
        try {
            connection.outputStream.use { out ->
                out.write("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"fixtures.csv\"\r\nContent-Type: text/csv\r\n\r\n".toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
            val response = stream.bufferedReader().use { it.readText() }
            if (connection.responseCode !in 200..299) error("HTTP ${connection.responseCode}: $response")
            response
        } finally { connection.disconnect() }
    }

class SyncWorker(context: android.content.Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = try {
        val base = applicationContext.getSharedPreferences("slowt-settings", 0)
            .getString("api_base", BuildConfig.API_BASE_URL) ?: BuildConfig.API_BASE_URL
        apiRequest(base, "/api/data/synchronize", "POST", "{}")
        Result.success()
    } catch (e: Exception) {
        if (runAttemptCount < 5) Result.retry() else Result.failure()
    }
    companion object {
        fun schedule(context: android.content.Context) {
            val request = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "slowt-authorized-feed-sync", ExistingPeriodicWorkPolicy.KEEP, request)
        }
    }
}
