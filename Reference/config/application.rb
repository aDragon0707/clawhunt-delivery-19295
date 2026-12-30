ENV['BUNDLE_GEMFILE'] ||= File.expand_path('../Gemfile', __dir__)
require "bundler/setup"
require "rails"
require "active_record/railtie"
require "action_controller/railtie"
require "action_view/railtie"
require "securerandom"
require "sqlite3"
module InspectDesk
  class Application < Rails::Application
    config.load_defaults 7.2
    config.eager_load = false
    config.enable_reloading = false
    config.consider_all_requests_local = false
    config.secret_key_base = SecureRandom.hex(64)
    config.hosts = ["localhost","127.0.0.1"]
    config.time_zone = 'Beijing'
    config.logger = Logger.new($stderr)
    config.log_level = :warn
    config.active_record.schema_format = :ruby
    config.action_controller.allow_forgery_protection = true
    config.action_dispatch.show_exceptions = :rescuable
  end
end
