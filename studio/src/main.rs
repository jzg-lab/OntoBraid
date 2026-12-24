//! Standalone Studio uses its own local page and governance worker.
#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    ontobraid_studio::run(std::path::Path::new(env!("CARGO_MANIFEST_DIR")), &args).await
}
